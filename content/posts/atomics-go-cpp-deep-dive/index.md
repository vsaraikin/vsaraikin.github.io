---
title: "Atomics in Go and C++: How They Actually Work"
date: 2026-01-21
lastmod: 2026-12-01
draft: false
description: "A deep dive into atomic operations: how they work at the hardware level, why they're faster than mutexes, memory ordering, and when to use them."
tags: ["go", "c++", "concurrency", "performance"]
---

You have a counter that multiple goroutines increment, so you reach for a mutex. For a single integer, that's like hiring a security guard to protect a light switch.

Atomic operations exist for exactly this case. They're simpler than a mutex, they hold up better under contention, and they're built directly into the CPU. Most developers don't understand _how_ they work, though, which leads to subtle bugs and missed optimizations.

## What makes an operation "atomic"?

An operation is atomic if it completes in a single, indivisible step. No other thread can see it half-done.

Consider incrementing a counter:

```go
counter++  // NOT atomic
```

This line is three operations:

1. Read `counter` from memory
2. Add 1 to the value
3. Write result back to memory

If two goroutines do this simultaneously:

![Two goroutines each run READ(0), ADD(1), WRITE(1); the second reads before the first writes, so the counter ends at 1 instead of 2](static/lost-update.svg)
*Goroutine 2 reads 0 before goroutine 1 writes, so both writes store 1.*

Both read 0 and both write 1, so one increment is lost.

## How does the CPU make operations atomic?

`counter++` is three steps (read, add, write), and another core can interfere between any of them. We need all three to happen as one indivisible operation.

CPUs solve this at the hardware level, in two different ways.

### x86: the LOCK prefix

On Intel/AMD processors, certain instructions can be prefixed with `LOCK`. This tells the CPU: "I own this cache line until this instruction completes. No other core can read or write it."

```nasm
; Normal increment (NOT atomic — 3 separate operations)
MOV  EAX, [counter]    ; 1. Read counter into register
ADD  EAX, 1            ; 2. Add 1
MOV  [counter], EAX    ; 3. Write back

; Atomic increment (ONE operation, indivisible)
MOV  EAX, 1
LOCK XADD [counter], EAX  ; Read + Add + Write in a single instruction
```

`LOCK` works through the cache coherence protocol (MESI).

> **What is MESI?** Each cache line on each core is in one of four states: **Modified** (I changed it, only I have it), **Exclusive** (only I have it, matches RAM), **Shared** (multiple cores have it, read-only), or **Invalid** (stale, don't use). When one core wants to write, it sends a message to all other cores: "invalidate your copy." Only after they confirm does the write proceed. This is how cores stay in sync without a central lock: they negotiate ownership of cache lines through these state transitions.

When a core executes a `LOCK`ed instruction:

1. The core acquires exclusive ownership of the cache line containing the address (MESI "Modified" state)
2. While it holds exclusive ownership, no other core can even _read_ that cache line; their requests are queued
3. The core performs the full read-modify-write inside its own cache
4. Only then does it release the cache line, and other cores can access it again

This isn't a global bus lock (that was the old, slow approach). Modern CPUs lock only the specific cache line, which is 64 bytes, and other cores can still access different memory freely. The "lock" is the MESI protocol refusing to share that one cache line until the operation completes.

The main x86 atomic instructions:

| Instruction    | What it does                                                     | Go equivalent                |
| -------------- | ---------------------------------------------------------------- | ---------------------------- |
| `LOCK XADD`    | Read old value, add, write new, all at once                      | `atomic.AddInt64`            |
| `LOCK CMPXCHG` | If value == expected, replace it; otherwise return current value | `atomic.CompareAndSwapInt64` |
| `LOCK INC`     | Increment by 1                                                   | None. Go emits `LOCK XADD` for `atomic.AddInt64(&x, 1)` too |
| `LOCK XCHG`    | Swap value, return old                                           | `atomic.SwapInt64`           |

Here's how the full process looks when two cores try to atomically increment the same counter:

![x86 LOCK XADD: How two cores coordinate through cache line ownership](static/x86-lock-atomic.svg)
*Core 1's request waits in the queue while Core 0 owns the cache line, so the two increments run one after the other.*

Core 0 gets exclusive ownership first. Core 1's request is queued until Core 0 finishes. No data is lost: both increments are applied sequentially.

### ARM: load-link / store-conditional (LL/SC)

ARM's original approach is different. Instead of locking a cache line, it uses an optimistic strategy: try the operation, and detect whether someone else interfered.

```nasm
retry:
    LDXR  X0, [counter]     ; 1. Load value AND mark the address as "exclusive"
    ADD   X0, X0, #1        ; 2. Add 1 (normal math, nothing special)
    STXR  W1, X0, [counter] ; 3. Store — but ONLY if no one else touched it
    CBNZ  W1, retry          ; 4. If store failed (W1 != 0), start over
```

Step by step:

1. `LDXR` (Load Exclusive) reads the value and sets an internal flag: "I'm working on address X"
2. You do your math normally. This is a regular ADD
3. `STXR` (Store Exclusive) tries to write back. The CPU checks: "Has any other core written to this cache line since my LDXR?" If not, the store succeeds (returns 0). If so, the store fails (returns 1) and your new value is discarded
4. On failure, you loop back and try again with the fresh value

The store fails when, between steps 1 and 3, another core has done its own `LDXR`/`STXR` on the same cache line. The hardware detects this through the cache coherence protocol: if the cache line was invalidated (another core took ownership), your exclusive reservation is lost.

Here's the same two-core scenario on ARM. Notice how Core 0's first attempt fails and it has to retry:

![ARM LL/SC: Core 0 fails on first attempt, retries with fresh value](static/arm-ll-sc-atomic.svg)
*Follow Core 0: its first STXR fails because Core 1's successful store cleared its monitor, and the retry stores 44.*

Both cores read 42. Core 1 writes 43 first. Core 0's store fails because its monitor was invalidated. It retries, reads the fresh value (43), and writes 44. Both increments are applied without losing data or locking anything.

### Which approach is better?

Neither. They have different tradeoffs.

x86 LOCK is guaranteed to succeed on the first try, but it blocks other cores from accessing that cache line, even just for reads. Under high contention, cores queue up waiting.

ARM LL/SC never blocks other cores, but under high contention `STXR` fails repeatedly and cores waste time retrying. In the worst case this is called livelock.

Newer ARM chips have both. ARMv8.1 added single-instruction atomics (the LSE extension): `LDADD` for add, `CAS` for compare-and-swap, `SWP` for swap. Apple M-series chips support them. On my M4 Pro, Go's `atomic.AddInt64` runs `LDADDAL` and Apple clang compiles `fetch_add` to `ldadd`. The Go runtime keeps the `LDAXR`/`STLXR` loop only as a fallback for CPUs without LSE. You can see both paths in [atomic_arm64.s](https://github.com/golang/go/blob/go1.25.1/src/internal/runtime/atomic/atomic_arm64.s).

As a programmer you get the same thing from all of them: a multi-step read-modify-write that behaves as a single atomic operation. The language and compiler choose the right instruction.

## Go's sync/atomic package

Go provides atomic operations through the `sync/atomic` package:

```go
package main

import (
    "fmt"
    "sync"
    "sync/atomic"
)

func main() {
    var counter int64 = 0
    var wg sync.WaitGroup

    for i := 0; i < 1000; i++ {
        wg.Add(1)
        go func() {
            defer wg.Done()
            for j := 0; j < 1000; j++ {
                atomic.AddInt64(&counter, 1)
            }
        }()
    }

    wg.Wait()
    fmt.Println("Counter:", counter)
}
```

Output:

```text
Counter: 1000000
```

The result is correct every time, with no mutex.

### Available operations

```go
// Load and Store
val := atomic.LoadInt64(&x)    // Atomic read
atomic.StoreInt64(&x, 42)      // Atomic write

// Add
atomic.AddInt64(&x, 1)         // Atomic increment
atomic.AddInt64(&x, -1)        // Atomic decrement

// Swap
old := atomic.SwapInt64(&x, 5) // Set to 5, return old value

// Compare-And-Swap (CAS)
swapped := atomic.CompareAndSwapInt64(&x, 0, 1)  // If x==0, set x=1
```

### The atomic.Value type

For arbitrary types, use `atomic.Value`:

```go
var config atomic.Value

// Writer goroutine
config.Store(Config{Timeout: 30 * time.Second})

// Reader goroutines (many)
cfg := config.Load().(Config)
```

This works well for configuration that's read frequently but updated rarely.

### Go 1.19+: typed atomics

Go 1.19 introduced typed atomics. `atomic.Pointer[T]` is generic, the rest are plain structs:

```go
var counter atomic.Int64
var flag atomic.Bool
var ptr atomic.Pointer[Config]

counter.Add(1)
flag.Store(true)
ptr.Store(&Config{Timeout: 30 * time.Second})
```

The API is cleaner and the performance is the same.

## C++ atomics: std::atomic

C++ provides atomics through `<atomic>`:

```cpp
#include <atomic>
#include <iostream>
#include <thread>
#include <vector>

int main() {
    std::atomic<int64_t> counter{0};
    std::vector<std::thread> threads;

    for (int i = 0; i < 1000; ++i) {
        threads.emplace_back([&counter]() {
            for (int j = 0; j < 1000; ++j) {
                counter.fetch_add(1, std::memory_order_relaxed);
            }
        });
    }

    for (auto& t : threads) {
        t.join();
    }

    std::cout << "Counter: " << counter.load() << "\n";
}
```

Output:

```text
Counter: 1000000
```

### C++ operations

```cpp
std::atomic<int64_t> x{0};

// Load and Store
int64_t val = x.load();              // Atomic read
x.store(42);                         // Atomic write

// Fetch-and-modify
x.fetch_add(1);                      // Add, return old value
x.fetch_sub(1);                      // Subtract, return old value
x.fetch_or(0xFF);                    // OR, return old value
x.fetch_and(0xFF);                   // AND, return old value

// Exchange
int64_t old = x.exchange(5);         // Set to 5, return old

// Compare-And-Swap
int64_t expected = 0;
bool success = x.compare_exchange_strong(expected, 1);
// If x==expected, set x=1 and return true
// If x!=expected, set expected=x and return false
```

## How much faster are atomics than mutexes?

It depends on contention. This benchmark measures both cases:

```go
// atomic_vs_mutex_bench_test.go
package atomics

import (
    "sync"
    "sync/atomic"
    "testing"
)

var (
    atomicCounter int64
    mutexCounter  int64
    mu            sync.Mutex
)

// One goroutine, no contention
func BenchmarkAtomicAdd_Single(b *testing.B) {
    for i := 0; i < b.N; i++ {
        atomic.AddInt64(&atomicCounter, 1)
    }
}

func BenchmarkMutex_Single(b *testing.B) {
    for i := 0; i < b.N; i++ {
        mu.Lock()
        mutexCounter++
        mu.Unlock()
    }
}

// GOMAXPROCS goroutines fighting over one counter
func BenchmarkAtomicAdd_Parallel(b *testing.B) {
    b.RunParallel(func(pb *testing.PB) {
        for pb.Next() {
            atomic.AddInt64(&atomicCounter, 1)
        }
    })
}

func BenchmarkMutex_Parallel(b *testing.B) {
    b.RunParallel(func(pb *testing.PB) {
        for pb.Next() {
            mu.Lock()
            mutexCounter++
            mu.Unlock()
        }
    })
}
```

Run with `go test -bench=. -benchmem` (Apple M4 Pro, 14 cores, Go 1.25.1):

```text
BenchmarkAtomicAdd_Single-14      725538948     1.70 ns/op    0 B/op    0 allocs/op
BenchmarkMutex_Single-14          628034683     1.92 ns/op    0 B/op    0 allocs/op
BenchmarkAtomicAdd_Parallel-14     24569772    47.51 ns/op    0 B/op    0 allocs/op
BenchmarkMutex_Parallel-14         12253572    90.79 ns/op    0 B/op    0 allocs/op
```

With one goroutine the two cost about the same. With 14 goroutines on one counter, the atomic is about 2x faster. Both get much slower under contention, because the cache line bounces between cores either way.

### Mutex overhead

An uncontended mutex is cheap. In Go, the fast path of `Lock` is a single CAS and the fast path of `Unlock` is a single atomic add. That's why the single-goroutine numbers are so close.

The cost shows up when the lock is already taken:

```text
Mutex Lock:
1. Try to acquire (atomic CAS)
2. If CAS fails, spin briefly
3. If still contended, park the goroutine (Go) or sleep in the kernel (C++)
4. Wait to be woken when the lock is available
5. Get scheduled again

Mutex Unlock:
1. Release lock (atomic add or store)
2. Check if waiters exist
3. If waiters, wake one
```

An atomic operation:

```text
Atomic Add:
1. Execute LOCK XADD (x86) or LDADD (ARM)
Done.
```

A contended atomic still waits for the cache line, but it never parks, sleeps or gets rescheduled.

### C++ benchmark

```cpp
// atomic_vs_mutex_bench.cpp
// Compile: g++ -O2 -pthread atomic_vs_mutex_bench.cpp -o bench

#include <atomic>
#include <chrono>
#include <iostream>
#include <mutex>
#include <thread>
#include <vector>

constexpr int ITERATIONS = 100'000'000;
constexpr int THREADS = 4;

std::atomic<int64_t> atomic_counter{0};
int64_t mutex_counter = 0;
std::mutex mtx;

void bench_atomic() {
    auto start = std::chrono::high_resolution_clock::now();

    std::vector<std::thread> threads;
    for (int t = 0; t < THREADS; ++t) {
        threads.emplace_back([]() {
            for (int i = 0; i < ITERATIONS / THREADS; ++i) {
                atomic_counter.fetch_add(1, std::memory_order_relaxed);
            }
        });
    }
    for (auto& t : threads) t.join();

    auto elapsed = std::chrono::high_resolution_clock::now() - start;
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(elapsed).count();
    std::cout << "Atomic:  " << ms << " ms\n";
}

void bench_mutex() {
    auto start = std::chrono::high_resolution_clock::now();

    std::vector<std::thread> threads;
    for (int t = 0; t < THREADS; ++t) {
        threads.emplace_back([]() {
            for (int i = 0; i < ITERATIONS / THREADS; ++i) {
                std::lock_guard<std::mutex> lock(mtx);
                mutex_counter++;
            }
        });
    }
    for (auto& t : threads) t.join();

    auto elapsed = std::chrono::high_resolution_clock::now() - start;
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(elapsed).count();
    std::cout << "Mutex:   " << ms << " ms\n";
}

int main() {
    bench_atomic();
    bench_mutex();

    std::cout << "\nAtomic result: " << atomic_counter << "\n";
    std::cout << "Mutex result:  " << mutex_counter << "\n";
}
```

Output on the same M4 Pro (Apple clang 21, macOS):

```text
Atomic:  951 ms
Mutex:   1272 ms

Atomic result: 100000000
Mutex result:  100000000
```

That's about 1.3x faster with atomics. The gap depends a lot on the platform's mutex and on how many threads fight over the lock, so measure on the system you care about.

![Atomic versus mutex increment cost in Go and C++](static/chart-atomic-vs-mutex.svg)
*The three measurements from this section. Uncontended, the two cost about the same, and the gap opens once goroutines or threads fight over the counter.*

## Memory ordering: the hard part

Memory ordering is where atomics get tricky. Consider:

```cpp
std::atomic<bool> ready{false};
int data = 0;

// Thread 1
data = 42;
ready.store(true, std::memory_order_relaxed);

// Thread 2
while (!ready.load(std::memory_order_relaxed)) { /* spin */ }
std::cout << data;  // Always 42?
```

You'd expect Thread 2 to print 42. But with `relaxed` ordering, it might print 0.

CPUs and compilers reorder operations for performance, so Thread 1 might execute:

```cpp
ready.store(true, std::memory_order_relaxed);  // Reordered before data=42!
data = 42;
```

With plain `ready.store(true)` and `ready.load()` this can't happen. The default ordering is `seq_cst`, and the code always prints 42.

### Memory order options (C++)

C++ provides explicit control:

```cpp
std::memory_order_relaxed   // No ordering guarantees
std::memory_order_acquire   // All reads after this see writes before the release
std::memory_order_release   // All writes before this are visible after acquire
std::memory_order_acq_rel   // Both acquire and release
std::memory_order_seq_cst   // Full sequential consistency (default)
```

The cheapest safe version:

```cpp
// Thread 1
data = 42;
ready.store(true, std::memory_order_release);  // Barrier: don't reorder above

// Thread 2
while (!ready.load(std::memory_order_acquire)) { }  // Barrier: don't reorder below
std::cout << data;  // Guaranteed 42
```

### Go's memory model

Go's atomics have simpler semantics. As of Go 1.19, atomic operations are sequentially consistent by default, which is the strongest guarantee.

```go
// Thread 1
data = 42
atomic.StoreInt32(&ready, 1)

// Thread 2
for atomic.LoadInt32(&ready) == 0 { }
fmt.Println(data)  // Guaranteed 42
```

Go handles the memory barriers for you. You get less control and fewer bugs.

## Compare-and-swap: the building block

CAS is the most powerful atomic operation. It's how you build lock-free data structures.

```go
// CAS: if *addr == old, set *addr = new and return true
// Otherwise, return false
func CompareAndSwapInt64(addr *int64, old, new int64) bool
```

### Example: lock-free counter with CAS

```go
func incrementWithCAS(counter *int64) {
    for {
        old := atomic.LoadInt64(counter)
        new := old + 1
        if atomic.CompareAndSwapInt64(counter, old, new) {
            return  // Success!
        }
        // Someone else modified it; retry
    }
}
```

It gives the same result as `atomic.AddInt64`, but that's not how `AddInt64` is implemented. On x86 it's a single `LOCK XADD`, and on ARM with LSE it's a single `LDADDAL`. Neither one loops.

### Example: lock-free stack (Go)

```go
type Node struct {
    value int
    next  *Node
}

type Stack struct {
    head atomic.Pointer[Node]
}

func (s *Stack) Push(value int) {
    newNode := &Node{value: value}
    for {
        oldHead := s.head.Load()
        newNode.next = oldHead
        if s.head.CompareAndSwap(oldHead, newNode) {
            return
        }
    }
}

func (s *Stack) Pop() (int, bool) {
    for {
        oldHead := s.head.Load()
        if oldHead == nil {
            return 0, false
        }
        if s.head.CompareAndSwap(oldHead, oldHead.next) {
            return oldHead.value, true
        }
    }
}
```

There are no locks, and multiple goroutines can push and pop concurrently.

### C++ lock-free stack

```cpp
template<typename T>
class LockFreeStack {
    struct Node {
        T value;
        Node* next;
    };

    std::atomic<Node*> head{nullptr};

public:
    void push(T value) {
        Node* new_node = new Node{value, nullptr};
        Node* old_head = head.load(std::memory_order_relaxed);
        do {
            new_node->next = old_head;
        } while (!head.compare_exchange_weak(
            old_head, new_node,
            std::memory_order_release,
            std::memory_order_relaxed));
    }

    bool pop(T& result) {
        Node* old_head = head.load(std::memory_order_acquire);
        while (old_head) {
            if (head.compare_exchange_weak(
                    old_head, old_head->next,
                    std::memory_order_acquire,
                    std::memory_order_relaxed)) {
                result = old_head->value;
                delete old_head;  // Careful: ABA problem!
                return true;
            }
        }
        return false;
    }
};
```

Warning: this has the ABA problem. Real lock-free stacks need hazard pointers or epoch-based reclamation.

## Common pitfalls

### 1. Forgetting to use atomics everywhere

```go
// WRONG: Mixed atomic and non-atomic access
var counter int64

go func() { atomic.AddInt64(&counter, 1) }()
go func() { counter++ }()  // Data race!
```

If any access is atomic, all accesses must be atomic.

### 2. Load-modify-store races

Each atomic operation is individually atomic, but two separate atomic operations are not atomic together. Between the Load and the Store, another goroutine can change the value:

```go
// WRONG: another goroutine can change x between Load and Store
if atomic.LoadInt64(&x) == 0 {    // goroutine A reads 0
    // goroutine B also reads 0 here, sets x = 1
    atomic.StoreInt64(&x, 1)       // goroutine A overwrites B's work
}

// RIGHT: CAS does both check and set in one atomic step
// If x changed between our read and write, CAS fails and returns false
atomic.CompareAndSwapInt64(&x, 0, 1)
```

The "check-then-act" pattern is the most common source of atomics bugs. If you need to read a value and conditionally update it, always use CAS.

### 3. Ignoring memory ordering (C++)

CPUs reorder instructions for performance. With `relaxed` ordering, the CPU is free to execute `ready.store(true)` before `data = 42`, even though you wrote `data = 42` first. Another thread spinning on `ready` would see `true` but read stale (zero) data:

```cpp
// WRONG: CPU can execute ready.store BEFORE data = 42
// Thread 2 sees ready==true but data is still 0
data = 42;
ready.store(true, std::memory_order_relaxed);

// RIGHT: release guarantees everything above it is visible
// to any thread that does an acquire load on the same variable
data = 42;
ready.store(true, std::memory_order_release);
```

`release` acts as a one-way fence: no writes above it can be reordered below it. The paired `acquire` load on the reading side guarantees it sees all writes that happened before the `release`.

### 4. Over-using atomics

```go
// WRONG: Atomics for complex state
type User struct {
    name atomic.Value  // string
    age  atomic.Int32
    // Need to update both together? Can't!
}

// RIGHT: Use mutex for complex state
type User struct {
    mu   sync.RWMutex
    name string
    age  int32
}
```

## Summary

Use atomics for simple counters and flags. Use mutexes for complex state. When in doubt, start with a mutex and move to atomics only if profiling shows it's necessary.

## References

- [Go sync/atomic Documentation](https://pkg.go.dev/sync/atomic)
- [Go Memory Model](https://go.dev/ref/mem)
- [C++ Atomic Operations Library](https://en.cppreference.com/w/cpp/atomic)
- [Intel x86 LOCK Prefix](https://www.felixcloutier.com/x86/lock)
- [ARM Load-Exclusive/Store-Exclusive](https://developer.arm.com/documentation/dht0008/a/arm-synchronization-primitives/exclusive-accesses)
- [Preshing on Programming: Memory Ordering](https://preshing.com/20120913/acquire-and-release-semantics/)
- [C++ Concurrency in Action](https://www.manning.com/books/c-plus-plus-concurrency-in-action-second-edition) - Anthony Williams
- [Lock-Free Programming](https://www.cs.cmu.edu/~410-s05/lectures/L31_LockFree.pdf) - CMU Lecture
