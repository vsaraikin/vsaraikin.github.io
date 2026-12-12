---
title: "asyncio Under the Hood: Generators, a Deque and select()"
date: 2026-12-11
draft: false
description: "What actually happens when you write await? Notes from reading CPython 3.14's asyncio source: coroutines, Futures, Tasks, the event loop, and an 80-line copy that works."
tags: ["python", "concurrency"]
---

I've written `async def` and `await` in Python for years, and for most of that time I couldn't answer a simple question: what happens when I write `await`? Where does my function go while it waits, and who brings it back?

Two small experiments made me want to find out.

- I started 1,000 tasks, each calling `await asyncio.sleep(0)` three times. That's 3,000 pauses, and the event loop got through all of them in 12 turns. Why 12?
- I added one task that calls `time.sleep(0.5)` by mistake. Another task that wakes up every 100 ms reported a gap of 555 ms. There was no error and no warning; everything just froze.

So I read the `asyncio` source in CPython 3.14.6. These are my notes, in the order things started to make sense to me.

## The short version

- A coroutine is a function that can pause in the middle and be resumed later.
- A Future is an empty box that will get a result at some point.
- A Task is the thing that resumes a coroutine when the box it's waiting for gets filled.
- The event loop is a to-do list, a list of timers, and one system call that says "wake me up when a socket has data or the next timer is due".
- All of it runs in one thread, so only one piece of your code runs at any moment.

![The layers of asyncio: coroutines, Task, event loop, selector, kernel, plus a thread pool on the side](static/asyncio-layers.svg)
*Everything on the left runs in a single thread.*

## What is a coroutine, really?

When you call an `async def` function, nothing runs. You get back a coroutine object.

That object works like a generator. You can push it forward by hand with `send(None)`: it runs until it has to wait for something, then pauses and hands you the thing it's waiting for.

Here it is without an event loop doing the pushing:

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
    yielded = coro.send(None)          # run until the first pause
    print(type(yielded).__name__)

asyncio.run(main())
```

```text
coroutine
Future
```

One `send(None)` went into `parent()`, then into `child()`, then into `asyncio.sleep()`, and came back out with a `Future`.

This was the first thing that surprised me. The Future came out from three functions deep, straight to whoever called `send()`. That's because `await` works like `yield from`: whatever is yielded at the bottom of a chain of awaits pops out at the very top.

## Does every await go through the event loop?

No, and this surprised me too.

If the thing you await finishes without waiting, `await` is basically a normal function call. Nothing pauses and the event loop never hears about it. I measured both cases:

- `await noop()`, a coroutine that just returns: 37 ns
- `await asyncio.sleep(0)`, which really hands control to the loop: 13.4 µs

That's about 360 times slower. Your code only pauses when a Future that isn't done yet shows up at the bottom of the chain.

## What is a Future?

A Future is a box with three things in it:

1. a state: pending, finished or cancelled
2. the result (or an exception), once there is one
3. a list of callbacks to run when it's finished

This is the part that makes `await` work, from `asyncio/futures.py`:

```python
def __await__(self):
    if not self.done():
        self._asyncio_future_blocking = True
        yield self  # This tells Task to wait for completion.
    ...
    return self.result()
```

In plain words: if I already have a result, return it. If not, hand myself up the chain and pause here.

One more detail I liked: when you call `set_result()`, the Future doesn't run its callbacks itself. It hands them to the event loop with `call_soon()`, and the loop runs them later.

## Who catches the Future and resumes the coroutine?

That's the job of `asyncio.Task`.

When you call `create_task(coro)`, the coroutine doesn't start yet. The Task only puts "step me" on the event loop's to-do list.

When the loop gets to it, the Task calls `coro.send(None)`, and one of three things happens:

1. The coroutine finished. The Task saves the return value as its own result. A Task is a Future too, so anyone awaiting the task gets woken up the same way.
2. The coroutine handed up a Future. The Task tells that Future "call my `__wakeup` when you're done" and stops. At this point the Task isn't in any of the event loop's lists. It just sits there, attached to the Future.
3. The coroutine handed up `None`. That's what `asyncio.sleep(0)` does. The Task puts itself back at the end of the to-do list.

![Task.__step sends None down through main, fetch and sleep to Future.__await__, and the Future comes back up as the return value of send](static/task-step.svg)
*Green: one `send(None)` going down. Blue: the Future coming back up.*

When the Future is finished, `__wakeup` calls `send(None)` again, and the coroutine continues right after the `yield` where it paused. If the Future failed, the Task calls `coro.throw(exc)` instead, so the exception appears at the `await` line in your code.

Cancellation uses the same path. `task.cancel()` cancels the Future the task is waiting on, the Task wakes up, and it throws `CancelledError` into your coroutine. Your code can catch that like any other exception, which is why the docs say `cancel()` doesn't guarantee the task will actually end up cancelled.

## What does the event loop do all day?

It keeps two lists:

- `_ready`: things to run right now (a `deque`)
- `_scheduled`: timers, sorted by when they're due (a heap)

And it repeats four steps forever:

1. Decide how long to sleep. If `_ready` has work, don't sleep at all. Otherwise, sleep until the nearest timer.
2. Ask the kernel to wake it up when one of its sockets has data, or after that timeout. This is one `select()` call (`kqueue` on macOS, `epoll` on Linux), and the thread really sleeps here.
3. Move things to `_ready`: callbacks for sockets that have data, and timers that are due.
4. Run everything that's in `_ready`.

![One turn of the event loop: pick a timeout, select, move ready callbacks to the deque, run them](static/run-once.svg)
*One turn of the loop. `select()` is the only place where it waits.*

A few things made more sense after reading this code (it's `_run_once` in `asyncio/base_events.py`).

An idle asyncio program uses no CPU. It's sitting inside one system call, waiting.

Step 4 only runs what was in `_ready` when it started, and anything added during step 4 waits for the next turn. That answers my "why 12?" question: all 1,000 tasks move forward together in one turn, three times, plus a few turns for startup and cleanup.

Callbacks never run anywhere else. The source says so in a comment: "This is the only place where callbacks are actually *called*. All other places just add them to ready."

## What happens during `await asyncio.sleep(1)`?

With all that, we can follow a whole sleep:

![The six steps of asyncio.sleep(1), from creating the Future to the coroutine continuing one second later](static/sleep-timeline.svg)
*Only the `select()` box takes real time.*

1. `sleep(1)` creates an empty Future and sets a timer: in 1 second, put a result in this Future.
2. `await` hands the Future up the chain to the Task, which asks to be woken up when it's done.
3. The loop has nothing else to do, so it calls `select()` with a 1 second timeout, and the thread sleeps.
4. One second later the timer is due. The loop runs it, the Future gets its result, and that schedules the Task's `__wakeup`.
5. On the next turn, `__wakeup` calls `send(None)`.
6. `sleep()` returns and your code continues.

There are no threads involved, only a timer and a Future.

`sleep(0)` is a special case. It doesn't create a Future; it pauses once with a bare `yield` (case 3 from the Task section). With a single task, every `sleep(0)` costs a full loop turn, including a `select(0)` system call. I timed `select(0)` alone at 12 µs on my machine, which is most of the 13.4 µs from before.

## How does it wait for the network?

The same way, with a socket instead of a timer. This is what `loop.sock_recv()` does:

1. It tries to read. The socket is non-blocking, so if data is already there, you get it right away and nothing pauses.
2. If there's no data, the kernel answers "would block" (`EAGAIN`). Then asyncio creates a Future and tells the selector to call it back when this socket is readable.
3. The coroutine pauses on that Future.
4. Later, `select()` reports the socket as readable. The callback reads the data and puts it in the Future.
5. From here it's exactly like the sleep: the Task wakes up and continues.

Streams (`open_connection`, `start_server`) keep the "call me when readable" callback registered all the time instead of adding and removing it, but it's the same idea.

Windows is different. Its event loop asks the OS to do the read and to report when it's finished, instead of asking when a socket is ready. I didn't look into it.

## Can I build my own?

Yes, and this is what finally made it click for me. Here are all the pieces above in about 80 lines, with no `import asyncio`: a Future, a Task, and a loop with a to-do list, timers and a selector.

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
            yield self                      # pause: hand the future to the Task
        return self.result

class Task(Future):
    def __init__(self, coro):
        super().__init__()
        self.coro = coro
        loop.call_soon(self.step)
    def step(self, _=None):
        try:
            fut = self.coro.send(None)      # run until the next pause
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
            # 1. how long can we sleep?
            timeout = 0 if self.ready else (
                max(0, self.timers[0][0] - time.monotonic()) if self.timers else None)
            # 2 + 3. wait for sockets, move ready ones to the to-do list
            for key, _ in self.sel.select(timeout):
                self.sel.unregister(key.fileobj)
                self.call_soon(key.data)
            # 3. move due timers to the to-do list
            while self.timers and self.timers[0][0] <= time.monotonic():
                _, _, fn, args = heapq.heappop(self.timers)
                self.call_soon(fn, *args)
            # 4. run what's on the to-do list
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

The reader waits on a socket while the writer sleeps for 200 ms and then sends, and the reader wakes up as soon as the data arrives, all in one thread.

The real `asyncio` adds a lot on top: cancellation, exceptions, context variables, thread safety, and a C version of `Task` and `Future` for speed. The control flow is the same as this.

## Why does `time.sleep()` freeze everything?

Now the 555 ms gap is easy to explain.

The loop is one thread. While your code runs, the loop isn't running, so it can't fire timers or read sockets until your code reaches an `await` that pauses.

Here's the experiment:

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

The third tick should have happened at 0.3 s. `bad()` held the thread from 0.25 s to 0.75 s, so the timer could only run at 0.755 s.

In real code the usual suspects are `requests.get()`, a synchronous database driver, a big `json.loads()`, or any CPU-heavy loop. To catch them, run with `PYTHONASYNCIODEBUG=1`, and the loop will log every callback that took longer than 100 ms.

## Why did my task disappear?

This one is weird. The event loop keeps only a weak reference to your tasks. A waiting task stays alive because the Future it waits on points back to it.

So if nobody else holds that Future, the Task and the Future only point at each other, and the garbage collector can delete both:

```python
import asyncio, gc

async def wait_forever():
    await asyncio.get_running_loop().create_future()   # nobody else holds this future

async def main():
    asyncio.create_task(wait_forever())    # result thrown away
    await asyncio.sleep(0)                 # let it start and pause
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

The fix is to keep a reference to your tasks (in a set, for example) or to use `asyncio.TaskGroup`, which keeps them for you.

## How do threads talk to the loop?

Only the loop's own thread is allowed to touch the to-do list. But some work has to happen in another thread:

- DNS lookups (`getaddrinfo`), which every `open_connection("example.com", 443)` does
- `asyncio.to_thread()` and `run_in_executor()`
- reading regular files, which can't be done without blocking on Linux or macOS

When a thread finishes, it calls `loop.call_soon_threadsafe()`. There's a catch, though: the loop might be asleep inside `select()` for an hour, and adding something to a list won't wake it up.

The loop solves this with a pair of connected sockets. It's always watching one end, and `call_soon_threadsafe()` writes one byte to the other end. The kernel sees data on a watched socket and wakes the loop up. I thought this was a very nice trick.

## Can I make tasks faster?

A little. By default, `create_task()` doesn't start your coroutine; it puts it on the to-do list. Even a coroutine that returns immediately has to wait for a full loop turn.

Python 3.12 added `asyncio.eager_task_factory`, which runs the coroutine right away until its first real pause. For 200,000 tasks that return immediately:

| Task factory | Time per task |
|---|---|
| default | 2.35 µs |
| `eager_task_factory` | 0.95 µs |

It only helps when tasks often finish without waiting, like a cache hit. It also changes the order in which things run, which is why it isn't the default.

## What changed in Python 3.14?

I noticed two things.

Tasks are now stored per thread, in a linked list, instead of in one global set of weak references. This matters for the free-threaded (no GIL) build, where event loops in different threads used to fight over that one set. Kumar Aditya, who made the change, wrote [a post about it](https://labs.quansight.org/blog/scaling-asyncio-on-free-threaded-python).

You can also see who is waiting for whom. `asyncio.print_call_graph(task)` shows where a task is paused and which tasks are waiting on it:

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

You can get the same thing from outside a running program with `python -m asyncio pstree <pid>`. On macOS that needs root; without it I got "insufficient permissions".

## Things I didn't figure out

- All my numbers are from one laptop: Python 3.14.6, macOS, Apple M4 Pro. Linux with `epoll` will give different numbers.
- I read the Python version of the code in `Lib/asyncio`. What actually runs is mostly a C version with the same logic, which is why the output above says `task_wakeup` and not `__wakeup`.
- I didn't look at the Windows event loop, subprocesses, signals, SSL, or `uvloop`.

## That's it

What helped me most was seeing that `asyncio` is generators, a to-do list, a heap of timers, and one system call that waits. Writing the 80-line version is what made it click, so I'd recommend trying it yourself.

If I got something wrong, I'd like to know.

## References

- CPython 3.14 source: [`base_events.py`](https://github.com/python/cpython/blob/3.14/Lib/asyncio/base_events.py), [`tasks.py`](https://github.com/python/cpython/blob/3.14/Lib/asyncio/tasks.py), [`futures.py`](https://github.com/python/cpython/blob/3.14/Lib/asyncio/futures.py), [`selector_events.py`](https://github.com/python/cpython/blob/3.14/Lib/asyncio/selector_events.py)
- [CPython internal docs: asyncio](https://github.com/python/cpython/blob/main/InternalDocs/asyncio.md)
- [PEP 492: Coroutines with async and await syntax](https://peps.python.org/pep-0492/)
- [PEP 3156: Asynchronous IO Support Rebooted](https://peps.python.org/pep-3156/)
- [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html)
- Kumar Aditya, [Scaling asyncio on Free-Threaded Python](https://labs.quansight.org/blog/scaling-asyncio-on-free-threaded-python)
- [asyncio docs: Developing with asyncio](https://docs.python.org/3/library/asyncio-dev.html)
