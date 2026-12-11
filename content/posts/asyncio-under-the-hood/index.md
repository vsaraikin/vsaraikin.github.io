---
title: "asyncio Under the Hood: Generators, a Deque and select()"
date: 2026-12-11
draft: false
description: "Coroutines are generators, a Task is a loop over send(), and the event loop is a deque, a heap and one select() call. A walk through CPython 3.14's asyncio source, with a working 80-line copy."
tags: ["python", "concurrency"]
---

Start 1,000 tasks, and have each one call `await asyncio.sleep(0)` three times. That is 3,000 suspensions and 3,000 resumptions. The event loop gets through all of them in 12 turns.

Now add one task that calls `time.sleep(0.5)` by mistake. Another task, which wakes up every 100 ms, reports a gap of 555 ms. Nothing raises an exception or logs a warning; the whole process simply stops for half a second.

Both numbers follow from a few hundred lines of CPython. This post reads those lines in CPython 3.14.6 and then rebuilds the core of `asyncio` in 80 lines of plain Python.

![The layers of asyncio: coroutines, Task, event loop, selector, kernel, plus a thread pool on the side](static/asyncio-layers.svg)
*The parts this post covers. Everything on the left runs in a single thread.*

## A coroutine is a generator you can't iterate

An `async def` function returns a coroutine object when you call it, and nothing in its body runs yet. The object has the same three methods as a generator: `send()`, `throw()` and `close()`. Calling `send(None)` runs the body until it hits something that has to wait, and returns what that thing yielded.

You can do this by hand, without an event loop driving the coroutine:

```python
import asyncio

async def child():
    await asyncio.sleep(1)
    return 42

async def parent():
    return await child()

async def main():
    coro = parent()
    print(type(coro).__name__)
    yielded = coro.send(None)          # run until the first suspension
    print(type(yielded).__name__, yielded._asyncio_future_blocking)
    yielded.cancel()
    try:
        coro.send(None)
    except asyncio.CancelledError:
        print("cancelled")

asyncio.run(main())
```

```text
coroutine
Future True
cancelled
```

One `send(None)` went through `parent()`, into `child()`, into `asyncio.sleep()`, and came back out with a `Future`. It skipped every function in between, because `await` works like `yield from`, so a value yielded at the bottom of a chain of awaits comes out at the top, no matter how deep the chain is.

So `await` by itself doesn't involve the event loop. When the coroutine you await finishes without waiting for anything, it runs like a normal function call. On my machine, `await noop()` costs about 37 ns, while `await asyncio.sleep(0)`, which really hands control back to the event loop, costs 13.4 µs, 360 times more.

## The bottom of every chain is a Future

Anything in `asyncio` that waits ends at a `Future`. Here is its `__await__`, copied from `asyncio/futures.py`:

```python
def __await__(self):
    if not self.done():
        self._asyncio_future_blocking = True
        yield self  # This tells Task to wait for completion.
    if not self.done():
        raise RuntimeError("await wasn't used with future")
    return self.result()  # May raise too.
```

When the result is already there, nothing is yielded, and `await fut` returns the result straight away. Otherwise the future sets a flag, yields itself, and the coroutine freezes at that `yield`. When something later calls `send(None)` again, the code picks up after the `yield` and returns the result.

A Future has no idea who is waiting on it. It holds a state (pending, finished or cancelled), a result or an exception, and a list of callbacks. `set_result()` stores the value and passes each callback to `loop.call_soon()`. It does not call any of them itself.

## Task is a loop over send()

Someone has to catch the yielded Future and call `send()` again when it completes. That is `asyncio.Task`. Its `__init__` saves the coroutine and makes the first call:

```python
self._loop.call_soon(self.__step, context=self._context)
```

So `create_task()` doesn't run anything; it puts `__step` in the event loop's queue. Here is `__step`, from `asyncio/tasks.py`, with the error cases removed:

```python
def __step_run_and_handle_result(self, exc):
    coro = self._coro
    try:
        if exc is None:
            result = coro.send(None)
        else:
            result = coro.throw(exc)
    except StopIteration as exc:
        super().set_result(exc.value)          # coroutine returned
    except exceptions.CancelledError as exc:
        super().cancel()
    except BaseException as exc:
        super().set_exception(exc)
    else:
        if getattr(result, '_asyncio_future_blocking', None):
            result._asyncio_future_blocking = False
            result.add_done_callback(self.__wakeup, context=self._context)
            self._fut_waiter = result
        elif result is None:
            # bare yield: give up the CPU for one loop iteration
            self._loop.call_soon(self.__step, context=self._context)
```

There are three possible outcomes:

- The coroutine returned. `StopIteration` carries the return value, and the Task stores it as its own result. A Task is a `Future` subclass, so whoever awaits the task now gets woken up the same way.
- The coroutine yielded a Future. The Task registers `__wakeup` as that Future's callback and returns. Nothing is scheduled. Until the Future completes, the Task appears nowhere in the event loop's data structures.
- The coroutine yielded `None`. This is what `asyncio.sleep(0)` does: the Task puts itself back at the end of the queue.

`__wakeup` calls `future.result()`. When that raises, it passes the exception to `__step(exc)`, which throws it into the coroutine at the point where it stopped. Otherwise it calls `__step()`, and the next `send(None)` sends the coroutine back down the chain to the `yield` inside `Future.__await__`.

![Task.__step sends None down through main, fetch and sleep to Future.__await__, and the Future comes back up as the return value of send](static/task-step.svg)
*One step of a Task. The green arrows are one `send(None)` call; the blue arrow is its return value.*

Cancellation uses the same path. `task.cancel()` cancels the Future the task is waiting on (`_fut_waiter`). That Future's callbacks run, `__wakeup` sees a `CancelledError` from `result()`, and `__step` throws it into the coroutine. The coroutine gets a `CancelledError` from whichever `await` it was stopped at, and it can catch it like any other exception. That is why the documentation warns that `cancel()` doesn't guarantee the task will end up cancelled.

## The event loop is a deque, a heap and select()

The loop has two queues. `_ready` is a `collections.deque` of callbacks that can run right away. `_scheduled` is a heap of timers sorted by deadline. Every callback, whether it's a Task step, a future callback or a timer, is wrapped in a `Handle` object that holds the function, its arguments and a `contextvars.Context`.

`run_forever()` calls `_run_once()` in a loop. This is the shortened version from `asyncio/base_events.py`:

```python
def _run_once(self):
    timeout = None
    if self._ready or self._stopping:
        timeout = 0
    elif self._scheduled:
        timeout = self._scheduled[0]._when - self.time()   # nearest timer
        timeout = min(max(timeout, 0), MAXIMUM_SELECT_TIMEOUT)

    event_list = self._selector.select(timeout)
    self._process_events(event_list)        # reader/writer callbacks -> _ready

    end_time = self.time() + self._clock_resolution
    while self._scheduled and self._scheduled[0]._when < end_time:
        handle = heapq.heappop(self._scheduled)
        self._ready.append(handle)          # due timers -> _ready

    ntodo = len(self._ready)
    for i in range(ntodo):
        handle = self._ready.popleft()
        if not handle._cancelled:
            handle._run()
```

![One turn of the event loop: pick a timeout, select, move ready callbacks to the deque, run them](static/run-once.svg)
*Every turn of the loop has the same four steps. `select()` is the only place where the thread sleeps.*

When `_ready` has work, `select()` gets a timeout of 0 and only checks the sockets. When `_ready` is empty, the loop sleeps until the earliest timer is due, up to `MAXIMUM_SELECT_TIMEOUT`, which is 24 hours. An idle asyncio program sits inside one `kevent()` or `epoll_wait()` system call and uses no CPU.

The `ntodo` line is easy to miss. The loop runs only the callbacks that were already in `_ready` when this step started. Callbacks added while they run wait for the next turn, after another `select()`. So tasks that keep yielding with `sleep(0)` can't stop network events from being processed, and it explains the 12 turns from the start: all 1,000 tasks advance in the same turn, three times, plus a few turns for starting up, collecting results and shutting down.

Cancelled timers stay in the heap. `handle.cancel()` only sets a flag, because removing an item from the middle of a heap is expensive. The loop drops cancelled timers when they reach the top of the heap. If there are more than 100 timers and more than half of them are cancelled, it rebuilds the heap without them. Code that sets a long timeout and almost always cancels it would otherwise fill the heap.

The last loop is the only place where callbacks run. The comment above it in the source says: "This is the only place where callbacks are actually *called*. All other places just add them to ready." `set_result()`, `call_soon()`, `call_later()` and I/O readiness all add to `_ready` and return.

## Following asyncio.sleep(1) from start to finish

With these pieces you can trace a full sleep. Here is the function, from `asyncio/tasks.py`:

```python
async def sleep(delay, result=None):
    if delay <= 0:
        await __sleep0()          # a bare `yield`
        return result
    loop = events.get_running_loop()
    future = loop.create_future()
    h = loop.call_later(delay, futures._set_result_unless_cancelled, future, result)
    try:
        return await future
    finally:
        h.cancel()
```

![The six steps of asyncio.sleep(1), from creating the Future to the coroutine continuing one second later](static/sleep-timeline.svg)
*What happens during `await asyncio.sleep(1)`. Only the select() box takes a measurable amount of time.*

1. `sleep(1)` creates a Future and puts a timer on the heap that will set its result.
2. `await future` yields the Future. It travels up through every caller to the Task, which registers `__wakeup` on it.
3. The loop has nothing ready, so it calls `select()` with a timeout of one second and the thread sleeps in the kernel.
4. `select()` returns, the timer is due, and the loop moves it to `_ready` and runs it. The Future gets its result, and `__wakeup` goes to `_ready`.
5. On the next turn, `__wakeup` calls `__step`, which calls `send(None)`.
6. The `yield` inside `Future.__await__` returns, `sleep()` returns, and your code continues.

The `finally: h.cancel()` is for the other case: when the task is cancelled during the sleep, the timer is no longer needed, and this is how it ends up as one of the cancelled entries in the heap.

`sleep(0)` takes a different path. It doesn't create a Future or a timer. A bare `yield` makes `__step` reschedule the Task right away. With a single task, each `sleep(0)` costs one full loop turn, and each turn makes one `select(0)` system call. Timed separately, `select(0)` on kqueue takes 12 µs on this machine, so it accounts for almost all of the 13.4 µs.

## Sockets: try first, then ask the kernel

Timers wake the loop up through the `select()` timeout. Sockets wake it up through the result of `select()`. Here is `sock_recv` from `asyncio/selector_events.py`:

```python
async def sock_recv(self, sock, n):
    try:
        return sock.recv(n)                  # non-blocking socket: may succeed now
    except (BlockingIOError, InterruptedError):
        pass
    fut = self.create_future()
    fd = sock.fileno()
    handle = self._add_reader(fd, self._sock_recv, fut, sock, n)
    fut.add_done_callback(functools.partial(self._sock_read_done, fd, handle=handle))
    return await fut
```

It tries the read first, and it often succeeds, because the data has already arrived. Only when the kernel answers `EAGAIN` does it register the file descriptor with the selector and wait on a Future. When `select()` later reports the descriptor as readable, `_process_events` puts `_sock_recv` into `_ready`. That function reads the data and calls `fut.set_result(data)`, and from there it works exactly like the sleep.

The selector comes from the standard `selectors` module. `DefaultSelector` is `KqueueSelector` on macOS and `EpollSelector` on Linux. Windows uses a different loop, the `ProactorEventLoop` built on IOCP, which starts operations and waits to be told they completed, instead of waiting to be told a socket is ready.

Streams (`asyncio.open_connection`, `start_server`) don't use `sock_recv`. They use transports and protocols: a reader callback stays registered all the time, reads up to 256 KiB per wake-up, and pushes the bytes into a `StreamReader`. The idea is the same, and there is less registering and unregistering.

## The whole thing in 80 lines

Here is everything above as a standalone program. It has a Future, a Task, a loop with a ready queue, a timer heap and a selector, and it handles sleep and socket reads. It doesn't import `asyncio`:

```python
import heapq, selectors, socket, time
from collections import deque

class Future:
    def __init__(self):
        self.done, self.result, self.callbacks = False, None, []
    def set_result(self, value):
        self.done, self.result = True, value
        for cb in self.callbacks:
            loop.call_soon(cb, self)
    def __await__(self):
        if not self.done:
            yield self                      # suspend: hand the future to the Task
        return self.result

class Task(Future):
    def __init__(self, coro):
        super().__init__()
        self.coro = coro
        loop.call_soon(self.step)
    def step(self, _=None):
        try:
            fut = self.coro.send(None)      # run until the next await that blocks
        except StopIteration as e:
            self.set_result(e.value)
        else:
            fut.callbacks.append(self.step) # resume when that future is done

class Loop:
    def __init__(self):
        self.ready, self.timers = deque(), []
        self.sel = selectors.DefaultSelector()
    def call_soon(self, fn, *args):
        self.ready.append((fn, args))
    def call_later(self, delay, fn, *args):
        heapq.heappush(self.timers, (time.monotonic() + delay, id(fn), fn, args))
    def run_until_complete(self, coro):
        main = Task(coro)
        while not main.done:
            timeout = 0 if self.ready else (
                max(0, self.timers[0][0] - time.monotonic()) if self.timers else None)
            for key, _ in self.sel.select(timeout):
                self.sel.unregister(key.fileobj)
                self.call_soon(key.data)
            while self.timers and self.timers[0][0] <= time.monotonic():
                _, _, fn, args = heapq.heappop(self.timers)
                self.call_soon(fn, *args)
            for _ in range(len(self.ready)):
                fn, args = self.ready.popleft()
                fn(*args)
        return main.result

loop = Loop()

async def sleep(delay):
    fut = Future()
    loop.call_later(delay, fut.set_result, None)
    await fut

async def recv(sock, n):
    fut = Future()
    loop.sel.register(sock, selectors.EVENT_READ, lambda: fut.set_result(sock.recv(n)))
    return await fut

start = time.monotonic()
def log(msg): print(f"{(time.monotonic() - start)*1000:4.0f} ms  {msg}")

async def reader(sock):
    log("reader: waiting for data")
    data = await recv(sock, 100)
    log(f"reader: got {data!r}")

async def writer(sock):
    await sleep(0.2)
    log("writer: sending")
    sock.send(b"hello")

async def main():
    a, b = socket.socketpair()
    a.setblocking(False); b.setblocking(False)
    t1, t2 = Task(reader(a)), Task(writer(b))
    await t1; await t2
    return "done"

print(loop.run_until_complete(main()))
```

```text
   0 ms  reader: waiting for data
 201 ms  writer: sending
 201 ms  reader: got b'hello'
done
```

`await t1` works because `Task` inherits `__await__` from `Future`, the same way it does in `asyncio`. The real versions add cancellation, exception propagation, context variables, thread safety and a C implementation. `asyncio.Task` and `asyncio.Future` are the `_asyncio.Task` and `_asyncio.Future` types from `Modules/_asynciomodule.c`, and they follow the same control flow as the Python code in `tasks.py`.

## Threads talk to the loop through a socket

Only the loop's own thread may touch `_ready`. If another thread wants to schedule a callback, it calls `loop.call_soon_threadsafe()`, which appends the handle and then calls `_write_to_self()`:

```python
def _make_self_pipe(self):
    # A self-socket, really. :-)
    self._ssock, self._csock = socket.socketpair()
    ...
    self._add_reader(self._ssock.fileno(), self._read_from_self)

def _write_to_self(self):
    ...
    csock.send(b'\0')
```

The loop may be asleep in `select()` with a timeout of an hour. Appending to a deque won't wake it up, but a byte arriving on a socket the selector is watching will. This is the classic self-pipe trick, using a socket pair instead of a pipe.

Asyncio needs threads because some things can't be done without blocking. `loop.getaddrinfo()`, which every `open_connection("example.com", 443)` calls, runs the system resolver in the default `ThreadPoolExecutor` through `run_in_executor`. `asyncio.to_thread()` uses the same pool. Regular files have no non-blocking mode on Linux or macOS, so reading them from asyncio either goes through a thread (that is what `aiofiles` does) or blocks the loop. When a thread finishes its work, it passes the result back through `call_soon_threadsafe` and that byte on the socket.

## What this means for your code

### One blocking call stops everything

The loop is one thread running one callback at a time. While a callback runs, nothing else can: no timers fire, no sockets are read, no other task advances. Here is a ticker that wakes up every 100 ms, next to a task that calls `time.sleep(0.5)`:

```python
import asyncio, time

async def ticker():
    last = time.perf_counter()
    for _ in range(6):
        await asyncio.sleep(0.1)
        now = time.perf_counter()
        print(f"tick after {(now - last)*1000:5.0f} ms")
        last = now

async def bad():
    await asyncio.sleep(0.25)
    time.sleep(0.5)            # blocks the whole thread

async def main():
    await asyncio.gather(ticker(), bad())

asyncio.run(main())
```

```text
tick after   101 ms
tick after   100 ms
tick after   555 ms
tick after   101 ms
tick after   101 ms
tick after   100 ms
```

The third tick was due at 0.3 s. `bad()` held the thread from 0.25 s to 0.75 s, so the timer ran late, at 0.755 s. The same thing happens with CPU-heavy code, `requests.get()`, a synchronous database driver, or a large `json.loads()`. Run the program with `PYTHONASYNCIODEBUG=1` or `asyncio.run(main(), debug=True)` and the loop logs every callback that takes longer than 100 ms (`loop.slow_callback_duration`). That timing check is the `if self._debug` branch in `_run_once`.

### A task nobody holds can disappear

`create_task()` registers the task in `_scheduled_tasks`, which is a `weakref.WeakSet` in the Python implementation. The loop doesn't keep the task alive. What keeps a waiting task alive is the Future it waits on, because the Future's callback list holds the bound `__wakeup` method. When nothing else references that Future, the Task and the Future only reference each other, and the garbage collector removes them both:

```python
import asyncio, gc

async def wait_forever():
    await asyncio.get_running_loop().create_future()   # nobody else holds this future

async def main():
    asyncio.create_task(wait_forever())    # result thrown away
    await asyncio.sleep(0)                 # let it start and suspend
    gc.collect()
    await asyncio.sleep(0.1)
    print("main done")

asyncio.run(main())
```

```text
Task was destroyed but it is pending!
task: <Task pending name='Task-2' coro=<wait_forever() done, ...> wait_for=<Future pending cb=[Task.task_wakeup()]>>
main done
```

Real code is rarely this obvious, but the same thing happens with a background task that waits on a Future only it can see. The fix is to keep a reference: store tasks in a set and remove them when they finish, or use `asyncio.TaskGroup`, which keeps its children and waits for all of them.

### Eager tasks skip the first trip through the queue

By default, `create_task()` puts the first `__step` in `_ready`, so a coroutine that returns without awaiting anything still costs a full trip through the loop. Python 3.12 added `asyncio.eager_task_factory`, which runs the first step right away inside `create_task()`. When the coroutine finishes without suspending, the Task is done before `create_task()` returns, and it never goes into the queue.

On 200,000 tasks that return immediately, on an M4 Pro:

| Task factory | Time per task |
|---|---|
| default | 2.35 µs |
| `eager_task_factory` | 0.95 µs |

The gain only applies to coroutines that often finish without waiting, a cache hit being the usual example. Eager tasks also change ordering: the task's code runs before `create_task()` returns, not after the caller's next `await`, and code that depends on that order breaks. That is why eager tasks are not the default.

## What Python 3.14 changed

Two changes in 3.14 come from the same rewrite of how tasks are tracked.

The first is where tasks are stored. The C implementation no longer adds each task to a global `WeakSet`. It keeps a circular doubly linked list per thread and stores the current task in the thread state. Adding or removing a task means updating a couple of pointers. On the free-threaded build (no GIL), this lets several event loops in several threads scale with the number of threads, where before they all fought over the same set and the same reference counts. Kumar Aditya, who did the work, describes it in [Scaling asyncio on Free-Threaded Python](https://labs.quansight.org/blog/scaling-asyncio-on-free-threaded-python).

The second is that you can now see who is waiting for whom. Each Future records which tasks are awaiting it (the `future_add_to_awaited_by` call in `__step`). With that, `asyncio.print_call_graph()` prints where a task is suspended and the chain of tasks waiting on it:

```text
* Task(name='fetch-a', id=0x105940050)
  + Call stack:
  |   File '.../asyncio/tasks.py', line 704, in async sleep()
  |   File 'tree2.py', line 4, in async fetch()
  + Awaited by:
    * Task(name='crawler', id=0x10594c5f0)
      + Call stack:
      |   File '.../asyncio/taskgroups.py', line 121, in async TaskGroup._aexit()
      |   File '.../asyncio/taskgroups.py', line 72, in async TaskGroup.__aexit__()
      |   File 'tree2.py', line 7, in async crawl()
```

The same information is available from outside the process, with `python -m asyncio ps <pid>` and `python -m asyncio pstree <pid>`. This uses the new remote debugging support in 3.14 and reads the per-thread task lists from the process's memory, which is one reason the lists are per thread and not per loop. On macOS it needs root: without it I got "insufficient permissions". On Linux it needs the same ptrace permissions as a debugger.

## Limitations

- All numbers are from one machine: Python 3.14.6, macOS, Apple M4 Pro, kqueue. With epoll on Linux the per-turn cost will differ, but the ratios should stay about the same.
- I read the pure-Python implementations in `Lib/asyncio`. What runs is mostly the C version, which follows the same logic but is faster and sometimes uses different names (`task_wakeup` in the output above is the C name for `__wakeup`).
- I didn't cover the Windows proactor loop, subprocesses, signals, SSL, or `uvloop`, which replaces the whole loop with one written in Cython on top of libuv and runs the same Task and Future logic on top of it.

## References

- CPython 3.14 source: [`Lib/asyncio/base_events.py`](https://github.com/python/cpython/blob/3.14/Lib/asyncio/base_events.py), [`tasks.py`](https://github.com/python/cpython/blob/3.14/Lib/asyncio/tasks.py), [`futures.py`](https://github.com/python/cpython/blob/3.14/Lib/asyncio/futures.py), [`selector_events.py`](https://github.com/python/cpython/blob/3.14/Lib/asyncio/selector_events.py)
- [CPython internal docs: asyncio](https://github.com/python/cpython/blob/main/InternalDocs/asyncio.md)
- [PEP 492: Coroutines with async and await syntax](https://peps.python.org/pep-0492/)
- [PEP 3156: Asynchronous IO Support Rebooted](https://peps.python.org/pep-3156/)
- [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html)
- Kumar Aditya, [Scaling asyncio on Free-Threaded Python](https://labs.quansight.org/blog/scaling-asyncio-on-free-threaded-python)
- [gh-97696: asyncio eager tasks factory](https://github.com/python/cpython/issues/97696)
- [asyncio docs: Developing with asyncio](https://docs.python.org/3/library/asyncio-dev.html)
