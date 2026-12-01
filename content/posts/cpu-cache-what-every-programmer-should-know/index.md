---
title: "CPU Cache: What Every Programmer Should Know"
date: 2025-11-05
lastmod: 2026-12-01
draft: false
description: "A deep dive into CPU caches, cache coherence, virtual memory, and NUMA. With benchmarks showing why your code might be 10x slower than it should be."
tags: ["performance", "systems", "hardware"]
---

You change the order in which a loop reads an array. The algorithm and the data stay the same, and the runtime goes from 12ms to 620ms. That's 50x slower from access order alone.

Another one: two threads increment separate variables, with no shared state and no data race, and the code still runs 6x slower than it should.

Both are common, and both come from ignoring how CPUs access memory.

Your CPU runs at 4 GHz, which is 4 billion cycles per second, so each cycle takes 0.25 nanoseconds. Reading from RAM takes 100 nanoseconds. While it waits for one memory read, your CPU could execute 400 instructions, and it does nothing instead.

This is the **Memory Wall**, and everything in this article exists because of it.

## Why does memory have layers?

Modern CPUs have a hierarchy of memory, and each level trades size for speed:

![CPU Memory Hierarchy](static/cpu-memory-hierarchy.svg)
*Every core has its own L1 and L2, while L3 and RAM are shared, and each step down is slower and bigger.*

Each level is slower but bigger. L1 is tiny and very fast. RAM is huge and, in CPU terms, very slow.

The numbers:

| Level | Latency              | Size          | Analogy               |
| ----- | -------------------- | ------------- | --------------------- |
| L1    | ~1 ns (4 cycles)     | 32-64 KB      | Your desk             |
| L2    | ~4 ns (12 cycles)    | 256 KB - 1 MB | Filing cabinet        |
| L3    | ~12 ns (40 cycles)   | 8-64 MB       | Office storage room   |
| RAM   | ~100 ns (400 cycles) | 8-128 GB      | Warehouse across town |

When you access memory, the CPU checks L1 first. On a miss it checks L2, then L3. If all three miss, it goes to RAM and waits 400 cycles.

![Access latency by memory level: L1 about 1 ns, L2 about 4 ns, L3 about 12 ns, RAM about 100 ns](static/chart-cache-latency.svg)
*The latency column from the table, drawn to scale. One trip to RAM costs about as much as a hundred L1 hits.*

## Why can't you read just one byte?

You can't read a single byte from memory.

When you access address `0x1000`, the CPU fetches the entire **cache line** around that byte: 64 bytes on x86 (128 bytes on Apple M-series).

```text
Memory Address:     0x1000  0x1001  0x1002  ...  0x103F
                    ├───────────────────────────────────┤
                              64-byte cache line
```

This is why sequential access is fast:

```cpp
// C++: Sequential vs Random Access
#include <algorithm>
#include <vector>
#include <random>
#include <chrono>
#include <iostream>

int main() {
    constexpr size_t N = 10'000'000;
    std::vector<int64_t> arr(N);
    std::vector<size_t> indices(N);

    // Fill with data
    for (size_t i = 0; i < N; ++i) {
        arr[i] = i;
        indices[i] = i;
    }

    // Shuffle indices for random access
    std::random_device rd;
    std::mt19937 g(rd());
    std::shuffle(indices.begin(), indices.end(), g);

    // Sequential access
    int64_t sum = 0;
    auto start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < N; ++i) {
        sum += arr[i];  // Predictable, prefetcher-friendly
    }
    auto seq_time = std::chrono::high_resolution_clock::now() - start;
    volatile int64_t sink = sum;  // use the result, or -O2 deletes the loop

    // Random access
    sum = 0;
    start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < N; ++i) {
        sum += arr[indices[i]];  // Unpredictable, cache-hostile
    }
    auto rand_time = std::chrono::high_resolution_clock::now() - start;
    sink = sum;

    std::cout << "Sequential: "
              << std::chrono::duration_cast<std::chrono::milliseconds>(seq_time).count()
              << " ms\n";
    std::cout << "Random:     "
              << std::chrono::duration_cast<std::chrono::milliseconds>(rand_time).count()
              << " ms\n";
}
```

Typical output:

```text
Sequential: 12 ms
Random:     620 ms
```

Random access is 50x slower on the same data with the same operations. Only the access pattern changed.

The equivalent in Go:

```go
// Go version
for i := 0; i < len(arr); i++ {
    sum += arr[i]           // Fast: sequential
}
for i := 0; i < len(arr); i++ {
    sum += arr[indices[i]]  // Slow: random
}
```

### The prefetcher

The CPU has hardware that watches your access patterns. If you're reading addresses 0, 8, 16, 24... it predicts you'll want 32 next and fetches it before you ask.

This is why:

- Arrays are fast (predictable pattern)
- Linked lists are slow (unpredictable jumps)
- Binary trees are slow (random-ish access)

```text
Sequential traversal:
Address: 0 → 64 → 128 → 192 → 256
Prefetcher: "I see a pattern!" → Prefetches ahead
Result: ~1 ns per access

Linked list traversal:
Address: 0 → 4096 → 128 → 8192 → 512
Prefetcher: "???" → Can't predict
Result: ~50-100 ns per access
```

### Why is column iteration 7x slower?

C and C++ store 2D arrays in **row-major** order. Row 0 is contiguous in memory, then row 1, etc.

```text
Logical view:           Memory layout:
┌───┬───┬───┐
│ 0 │ 1 │ 2 │  Row 0    [0][1][2][3][4][5][6][7][8]
├───┼───┼───┤            ─────── ─────── ───────
│ 3 │ 4 │ 5 │  Row 1     Row 0   Row 1   Row 2
├───┼───┼───┤
│ 6 │ 7 │ 8 │  Row 2
└───┴───┴───┘
```

Iterating by rows is cache-friendly, and iterating by columns isn't:

```cpp
// matrix_traversal.cpp
#include <chrono>
#include <iostream>
#include <vector>

constexpr size_t SIZE = 10000;

int main() {
    // 10000 x 10000 matrix = 800 MB for int64_t
    std::vector<std::vector<int64_t>> matrix(SIZE, std::vector<int64_t>(SIZE, 1));

    int64_t sum = 0;

    // Row-major: sequential in memory
    auto start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < SIZE; ++i) {
        for (size_t j = 0; j < SIZE; ++j) {
            sum += matrix[i][j];  // Access: [0][0], [0][1], [0][2]...
        }
    }
    auto row_time = std::chrono::high_resolution_clock::now() - start;
    volatile int64_t sink = sum;  // use the result, or -O2 deletes the loop

    // Column-major: jumping around memory
    sum = 0;
    start = std::chrono::high_resolution_clock::now();
    for (size_t j = 0; j < SIZE; ++j) {
        for (size_t i = 0; i < SIZE; ++i) {
            sum += matrix[i][j];  // Access: [0][0], [1][0], [2][0]...
        }
    }
    auto col_time = std::chrono::high_resolution_clock::now() - start;
    sink = sum;

    std::cout << "Row-major:    "
              << std::chrono::duration_cast<std::chrono::milliseconds>(row_time).count()
              << " ms\n";
    std::cout << "Column-major: "
              << std::chrono::duration_cast<std::chrono::milliseconds>(col_time).count()
              << " ms\n";
}
```

Output:

```text
Row-major:    245 ms
Column-major: 1842 ms
```

Column-major is 7.5x slower. It's the same matrix and the same operation with the two loops swapped.

Each column access lands in a different row, about 80 KB away, so every single access is a cache miss. (A `std::vector` of vectors allocates each row separately, so the rows aren't one contiguous block, but each row is still contiguous and the effect is the same.)

### Why are linked lists 10x slower than vectors?

Linked lists are taught in every CS course, and they're terrible for cache performance.

```cpp
// list_vs_vector.cpp
#include <chrono>
#include <iostream>
#include <list>
#include <numeric>
#include <vector>

constexpr size_t N = 10'000'000;

int main() {
    // Vector: contiguous memory
    std::vector<int64_t> vec(N);
    std::iota(vec.begin(), vec.end(), 0);

    // List: scattered across heap
    std::list<int64_t> lst(vec.begin(), vec.end());

    int64_t sum = 0;

    // Sum vector
    auto start = std::chrono::high_resolution_clock::now();
    for (auto& val : vec) {
        sum += val;
    }
    auto vec_time = std::chrono::high_resolution_clock::now() - start;
    volatile int64_t sink = sum;  // use the result, or -O2 deletes the loop

    // Sum list
    sum = 0;
    start = std::chrono::high_resolution_clock::now();
    for (auto& val : lst) {
        sum += val;
    }
    auto lst_time = std::chrono::high_resolution_clock::now() - start;
    sink = sum;

    std::cout << "Vector: "
              << std::chrono::duration_cast<std::chrono::milliseconds>(vec_time).count()
              << " ms\n";
    std::cout << "List:   "
              << std::chrono::duration_cast<std::chrono::milliseconds>(lst_time).count()
              << " ms\n";
}
```

Output:

```text
Vector: 8 ms
List:   87 ms
```

The linked list is 10x slower. Each node is a pointer chase, and a pointer chase can be a cache miss. This list was built in one go, so its nodes sit close together. A list that has seen inserts and deletes for a while is scattered across the heap and does worse.

This is why Bjarne Stroustrup's [recommendation](https://isocpp.org/blog/2014/06/stroustrup-lists) is to "use std::vector by default".

## Why are my "independent" variables slow?

Take two goroutines, each incrementing its own counter. There's no shared data and there are no locks, so it should be embarrassingly parallel:

```go
type Counters struct {
    a int64  // goroutine 1 uses this
    b int64  // goroutine 2 uses this
}

var counters Counters

// Goroutine 1
for i := 0; i < 1_000_000; i++ {
    atomic.AddInt64(&counters.a, 1)
}

// Goroutine 2
for i := 0; i < 1_000_000; i++ {
    atomic.AddInt64(&counters.b, 1)
}
```

They're accessing different variables, with no data race and no shared state, and it's still really slow.

The reason is that both `a` and `b` fit in the same 64-byte cache line:

```text
Cache Line (64 bytes):
┌────────┬────────┬──────────────────────────────────────────┐
│   a    │   b    │              padding...                  │
│ 8 bytes│ 8 bytes│              48 bytes                    │
└────────┴────────┴──────────────────────────────────────────┘
    ↑         ↑
  Core 1    Core 2
  writes    writes
```

When Core 1 writes to `a`, the cache coherence protocol invalidates Core 2's copy of the entire cache line. Core 2 must re-fetch. Then Core 2 writes to `b`, invalidating Core 1's copy. The line ping-pongs between the two cores for as long as the loops run.

### The fix: padding

```go
type CountersPadded struct {
    a   int64
    _   [56]byte  // padding to fill 64-byte cache line
    b   int64
    _   [56]byte
}
```

Now `a` and `b` are on different cache lines, and the ping-pong stops. On Apple M-series the line is 128 bytes, so the padding there has to be `[120]byte`.

I ran this on an Apple M4 Pro with Go 1.26.5. One op is the two goroutines above running to completion, 1,000,000 atomic increments each:

```text
BenchmarkFalseSharing-14     132    9054850 ns/op
BenchmarkPadded56-14         290    4154331 ns/op
BenchmarkPadded120-14        646    1853430 ns/op
```

With a full 128-byte line of padding it is 4.9x faster. The 56-byte version only gets about halfway there on this machine, because 64 bytes is half a line. The logic is the same, and the memory layout is the only difference.

With a plain `counters.a++` in place of the atomic add, I measured no difference between the three layouts on this machine. The effect shows up when every increment has to own the cache line, which is what an atomic add does.

### Full C++ benchmark

```cpp
// false_sharing.cpp
// Compile: g++ -std=c++17 -O2 -pthread false_sharing.cpp -o false_sharing

#include <atomic>
#include <chrono>
#include <iostream>
#include <thread>
#include <new>  // for hardware_destructive_interference_size

constexpr size_t N = 100'000'000;

// Bad: both counters likely share a cache line
struct CountersBad {
    std::atomic<int64_t> a{0};
    std::atomic<int64_t> b{0};
};

// Good: each counter on its own cache line
struct CountersGood {
    alignas(64) std::atomic<int64_t> a{0};
    alignas(64) std::atomic<int64_t> b{0};
};

// Even better: use the standard constant (C++17)
// Note: not all compilers define this yet
#ifdef __cpp_lib_hardware_interference_size
struct CountersBest {
    alignas(std::hardware_destructive_interference_size)
        std::atomic<int64_t> a{0};
    alignas(std::hardware_destructive_interference_size)
        std::atomic<int64_t> b{0};
};
#endif

template<typename T>
auto benchmark() {
    T counters;

    auto start = std::chrono::high_resolution_clock::now();

    std::thread t1([&]() {
        for (size_t i = 0; i < N; ++i) {
            counters.a.fetch_add(1, std::memory_order_relaxed);
        }
    });

    std::thread t2([&]() {
        for (size_t i = 0; i < N; ++i) {
            counters.b.fetch_add(1, std::memory_order_relaxed);
        }
    });

    t1.join();
    t2.join();

    return std::chrono::high_resolution_clock::now() - start;
}

int main() {
    std::cout << "sizeof(CountersBad):  " << sizeof(CountersBad) << " bytes\n";
    std::cout << "sizeof(CountersGood): " << sizeof(CountersGood) << " bytes\n\n";

    auto bad_time = benchmark<CountersBad>();
    auto good_time = benchmark<CountersGood>();

    std::cout << "False sharing:  "
              << std::chrono::duration_cast<std::chrono::milliseconds>(bad_time).count()
              << " ms\n";
    std::cout << "With padding:   "
              << std::chrono::duration_cast<std::chrono::milliseconds>(good_time).count()
              << " ms\n";
    std::cout << "Speedup:        "
              << std::chrono::duration<double>(bad_time).count() /
                 std::chrono::duration<double>(good_time).count()
              << "x\n";
}
```

Typical output:

```text
sizeof(CountersBad):  16 bytes
sizeof(CountersGood): 128 bytes

False sharing:  2847 ms
With padding:   498 ms
Speedup:        5.7x
```

The padded version uses 8x more memory (128 vs 16 bytes) but runs 5-6x faster. That's often a good trade.

### Alternative: manual padding

If `alignas` isn't available or you need more control:

```cpp
struct CountersManualPad {
    std::atomic<int64_t> a;
    char padding1[64 - sizeof(std::atomic<int64_t>)];  // Fill to 64 bytes
    std::atomic<int64_t> b;
    char padding2[64 - sizeof(std::atomic<int64_t>)];
};

static_assert(sizeof(CountersManualPad) == 128, "Check your padding");
```

## How do cores keep their caches consistent?

When Core 1 writes to address X, Core 2's cached copy of X becomes stale. The hardware handles this automatically through the **MESI protocol**.

MESI stands for the four states a cache line can be in:

| State         | Meaning                                                                                  |
| ------------- | ---------------------------------------------------------------------------------------- |
| **Modified**  | I have the only copy. It's dirty (not in RAM). Must write back before anyone else reads. |
| **Exclusive** | I have the only copy. It matches RAM. Can modify without telling anyone.                 |
| **Shared**    | Multiple cores have this line. All match RAM. Must notify others before modifying.       |
| **Invalid**   | This cache line is garbage. Must fetch from another core or RAM.                         |

### State transitions

![MESI State Transitions](static/mesi-state-transitions.svg)
*Blue arrows are this core's own reads and writes, red arrows are what another core's access does to the line.*

### Why this matters

Every time a core modifies data that another core has cached, it must:

1. Send an "I'm about to write" message
2. Wait for all other cores to invalidate their copies
3. Wait for acknowledgment
4. Only then, perform the write

This takes time. On a modern CPU, transitioning a cache line from Shared to Modified can take 40-100 cycles. That's an L3 hit or worse, where an L1 hit costs 4. Intel's [analysis guide for the Core i7](https://cs.uwaterloo.ca/~brecht/servers/docs/intel-perf-analysis-guide.pdf) puts a line that's modified in another core at about 75 cycles.

This is why lock-free doesn't mean contention-free. Even without locks, concurrent writes to nearby memory cause coherence traffic.

## Why are memory addresses fake?

None of the addresses your program uses are real. When your Go program accesses address `0x7fff5678`, that's a **virtual address**. The CPU translates it to a **physical address**, the actual location in RAM.

There are three reasons for this:

1. Isolation: process A can't access process B's memory
2. Flexibility: physical memory can be fragmented while virtual memory looks contiguous
3. Overcommit: you can allocate more virtual memory than there is physical RAM

### Page tables

Memory is divided into **pages** (typically 4 KB, and 16 KB on Apple silicon). The OS maintains a **page table** that maps virtual pages to physical frames:

![Page Table Translation](static/page-table-translation.svg)
*Only the page number goes through the page table, and the offset is carried over unchanged.*

The problem is that page tables are in memory too. To translate one address you need to read from memory, and that's slow.

### Multi-level page tables

Modern systems use hierarchical page tables (4 levels on x86-64):

![Multi-Level Page Tables](static/multi-level-page-table.svg)
*Each 9-bit slice of the virtual address picks one entry in one table, and the last 12 bits pick the byte inside the page.*

That's four memory accesses to translate one address. Four trips to RAM at 400 cycles each is 1,600 cycles to read one byte, which nobody could live with.

## How does the CPU avoid 4 memory lookups per access?

The **Translation Lookaside Buffer** (TLB) caches recent virtual-to-physical translations.

| Virtual Page | Physical Frame |
| ------------ | -------------- |
| 0x7fff5      | 0x1a3b7        |
| 0x7fff4      | 0x0042f        |
| 0x00401      | 0x89abc        |
| ...          | ...            |

The TLB has two levels. On recent Intel and AMD cores the first-level data TLB holds 64 to 72 entries, and the second level holds 1,536 to 3,072.

On a TLB hit, translation takes ~1 cycle. When both levels miss, the CPU does a page walk through 4 levels, which takes ~100-1000 cycles.

The TLB is tiny (a few thousand entries at most) but has a hit rate above 99% for most workloads. That's locality: programs tend to access the same pages repeatedly.

### TLB misses kill performance

Each TLB entry covers one page (4 KB). With the 64 first-level entries, you can cover 256 KB of memory with instant translations.

If your working set is larger, or you're jumping around memory randomly, TLB misses add up:

```go
// TLB-friendly: sequential access within pages
for i := 0; i < len(arr); i++ {
    sum += arr[i]  // Same page for many iterations
}

// TLB-hostile: jumping between many pages
for i := 0; i < 1000; i++ {
    for j := 0; j < 1000; j++ {
        sum += matrix[j][i]  // Different page each inner iteration
    }
}
```

### Huge pages

One solution is to use **huge pages** (2 MB or 1 GB instead of 4 KB).

- With 4 KB pages, a 64-entry TLB covers 256 KB
- With 2 MB pages, a 64-entry TLB covers 128 MB

Allocating huge pages in C++ on Linux:

```cpp
// huge_pages.cpp
#include <sys/mman.h>
#include <cstdlib>
#include <iostream>

int main() {
    constexpr size_t SIZE = 256 * 1024 * 1024;  // 256 MB

    // Request huge pages with mmap
    void* ptr = mmap(
        nullptr,
        SIZE,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS | MAP_HUGETLB,
        -1,
        0
    );

    if (ptr == MAP_FAILED) {
        // Fallback: try transparent huge pages
        ptr = mmap(
            nullptr,
            SIZE,
            PROT_READ | PROT_WRITE,
            MAP_PRIVATE | MAP_ANONYMOUS,
            -1,
            0
        );
        // Advise kernel to use huge pages
        madvise(ptr, SIZE, MADV_HUGEPAGE);
        std::cout << "Using transparent huge pages\n";
    } else {
        std::cout << "Using explicit huge pages\n";
    }

    // Use memory...
    int64_t* arr = static_cast<int64_t*>(ptr);
    for (size_t i = 0; i < SIZE / sizeof(int64_t); ++i) {
        arr[i] = i;
    }

    munmap(ptr, SIZE);
}
```

Enable transparent huge pages system-wide:

```bash
# Check current setting
cat /sys/kernel/mm/transparent_hugepage/enabled

# Enable
echo always | sudo tee /sys/kernel/mm/transparent_hugepage/enabled
```

In Go you can't control this directly, but the OS will automatically use huge pages for large allocations if transparent huge pages are enabled.

## Why is some RAM 50% slower than other RAM?

Multi-socket servers add another layer of complexity: **NUMA**, which stands for Non-Uniform Memory Access.

![NUMA Architecture](static/numa-architecture.svg)
*Memory attached to a core's own socket is the green path, and anything on the other socket has to cross the red interconnect.*

Each CPU socket has its own memory. Accessing local memory takes ~100 ns, and accessing the other socket's memory takes ~150 ns.

### The problem NUMA solves

In the old approach, SMP (Symmetric Multi-Processing), all CPUs share one memory bus, and that bus becomes the bottleneck as you add more cores. With many cores the bus is saturated, so adding more CPUs doesn't help because they all fight for the same bus.

NUMA gives each socket its own memory controller, so more sockets means more aggregate bandwidth. The price is that memory latency is no longer uniform.

### NUMA-aware programming

```go
// Bad: Thread on Socket 1 keeps accessing Socket 0's memory
data := make([]int, 1_000_000)  // Allocated on Socket 0
// ... thread migrates to Socket 1 ...
for i := range data {           // Every access crosses interconnect
    data[i]++
}

// Better: Keep data and threads together
// Use OS APIs to pin threads and allocate memory on same node
```

In Linux, you can use `numactl` or `libnuma` to control placement:

```bash
# Run process with memory and threads on node 0
numactl --cpunodebind=0 --membind=0 ./myprogram

# Check NUMA topology
numactl --hardware

# Monitor NUMA statistics
numastat -c
```

### C++: NUMA-aware memory allocation

```cpp
// numa_aware.cpp
// Compile: g++ -O2 numa_aware.cpp -lnuma -o numa_aware

#include <numa.h>
#include <sched.h>
#include <chrono>
#include <iostream>
#include <thread>
#include <vector>

constexpr size_t SIZE = 100'000'000;

void benchmark_local() {
    // Pin thread to node 0
    numa_run_on_node(0);

    // Allocate memory on node 0
    int64_t* arr = static_cast<int64_t*>(
        numa_alloc_onnode(SIZE * sizeof(int64_t), 0)
    );

    // Write first, so the pages really get allocated on node 0
    for (size_t i = 0; i < SIZE; ++i) {
        arr[i] = i;
    }

    // Access (same node)
    auto start = std::chrono::high_resolution_clock::now();
    int64_t sum = 0;
    for (size_t i = 0; i < SIZE; ++i) {
        sum += arr[i];
    }
    auto elapsed = std::chrono::high_resolution_clock::now() - start;

    std::cout << "Local access:  "
              << std::chrono::duration_cast<std::chrono::milliseconds>(elapsed).count()
              << " ms (sum=" << sum << ")\n";

    numa_free(arr, SIZE * sizeof(int64_t));
}

void benchmark_remote() {
    // Pin thread to node 0
    numa_run_on_node(0);

    // Allocate memory on node 1 (remote)
    int64_t* arr = static_cast<int64_t*>(
        numa_alloc_onnode(SIZE * sizeof(int64_t), 1)
    );

    // Write first, so the pages really get allocated on node 1
    for (size_t i = 0; i < SIZE; ++i) {
        arr[i] = i;
    }

    // Access (cross-node)
    auto start = std::chrono::high_resolution_clock::now();
    int64_t sum = 0;
    for (size_t i = 0; i < SIZE; ++i) {
        sum += arr[i];
    }
    auto elapsed = std::chrono::high_resolution_clock::now() - start;

    std::cout << "Remote access: "
              << std::chrono::duration_cast<std::chrono::milliseconds>(elapsed).count()
              << " ms (sum=" << sum << ")\n";

    numa_free(arr, SIZE * sizeof(int64_t));
}

int main() {
    if (numa_available() < 0) {
        std::cerr << "NUMA not available\n";
        return 1;
    }

    std::cout << "NUMA nodes: " << numa_max_node() + 1 << "\n\n";

    benchmark_local();
    benchmark_remote();
}
```

Output on a 2-socket system:

```text
NUMA nodes: 2

Local access:  89 ms (sum=4999999950000000)
Remote access: 134 ms (sum=4999999950000000)
```

Remote memory access is 50% slower. For memory-bound workloads, this adds up fast.

### C++: thread-local data pattern

A common pattern for NUMA-aware code is to have each thread own its data.

```cpp
// Per-thread data, allocated on thread's local node
struct alignas(64) ThreadData {
    std::vector<int64_t> local_data;
    int64_t result{0};
    // Padding to avoid false sharing between ThreadData instances
};

void worker(ThreadData& data, int node) {
    // Pin to specific NUMA node
    numa_run_on_node(node);

    // Allocate on local node
    data.local_data.resize(1'000'000);

    // Work on local data
    for (auto& val : data.local_data) {
        data.result += val;
    }
}
```

In Go you have less control, because the runtime moves goroutines between threads. You can still:

1. Start the process under `numactl --cpunodebind` so it only runs on one NUMA node's cores (the runtime sizes `GOMAXPROCS` from the CPU affinity mask)
2. Structure data to minimize cross-node access
3. Use worker pools where each worker owns its data

## What happens when you read one byte?

Here's everything that happens when your program reads address X:

![Memory Read Journey](static/memory-read-journey.svg)
*Follow the red arrows down to see how much each miss adds before the data comes back.*

The best case is 4 cycles and the worst case is 2000+ cycles. That's a 500x difference for the same instruction.

## Why does field order change struct size?

Compilers add padding to align fields. Bad ordering wastes memory and cache space.

```cpp
// struct_padding.cpp
#include <cstddef>
#include <iostream>

// Bad: 24 bytes due to padding
struct BadLayout {
    char a;      // 1 byte
                 // 7 bytes padding (align next field to 8)
    double b;    // 8 bytes
    char c;      // 1 byte
                 // 7 bytes padding (align struct to 8)
};

// Good: 16 bytes, no wasted space
struct GoodLayout {
    double b;    // 8 bytes
    char a;      // 1 byte
    char c;      // 1 byte
                 // 6 bytes padding (unavoidable for alignment)
};

// Check with offsetof
int main() {
    std::cout << "BadLayout:\n";
    std::cout << "  sizeof: " << sizeof(BadLayout) << "\n";
    std::cout << "  offsetof(a): " << offsetof(BadLayout, a) << "\n";
    std::cout << "  offsetof(b): " << offsetof(BadLayout, b) << "\n";
    std::cout << "  offsetof(c): " << offsetof(BadLayout, c) << "\n\n";

    std::cout << "GoodLayout:\n";
    std::cout << "  sizeof: " << sizeof(GoodLayout) << "\n";
    std::cout << "  offsetof(b): " << offsetof(GoodLayout, b) << "\n";
    std::cout << "  offsetof(a): " << offsetof(GoodLayout, a) << "\n";
    std::cout << "  offsetof(c): " << offsetof(GoodLayout, c) << "\n";
}
```

![BadLayout takes 24 bytes with 14 bytes of padding, GoodLayout takes 16 bytes with 6 bytes of padding](static/chart-struct-padding.svg)
*The two structs byte by byte. Moving `b` to the front removes 8 of the 14 padding bytes.*

Output:

```text
BadLayout:
  sizeof: 24
  offsetof(a): 0
  offsetof(b): 8
  offsetof(c): 16

GoodLayout:
  sizeof: 16
  offsetof(b): 0
  offsetof(a): 8
  offsetof(c): 9
```

Rule of thumb: order fields from largest to smallest.

```cpp
struct OptimalOrder {
    // 8-byte types first
    int64_t id;
    double value;
    void* ptr;

    // 4-byte types
    int32_t count;
    float ratio;

    // 2-byte types
    int16_t flags;

    // 1-byte types last
    char status;
    bool active;
};
```

## Practical checklist

### Data layout

- [ ] Keep related data together (same cache line)
- [ ] Order struct fields by size (largest first) to minimize padding
- [ ] Use arrays instead of pointer-heavy structures when possible
- [ ] Pad concurrent data to avoid false sharing

### Access patterns

- [ ] Prefer sequential access over random
- [ ] Process data in cache-line-sized chunks
- [ ] Iterate row-major (how C/Go store arrays)

### Concurrency

- [ ] Separate read-heavy and write-heavy data
- [ ] Pad counters and locks used by different cores
- [ ] Consider per-core data structures

### NUMA (multi-socket servers)

- [ ] Keep threads and their data on the same node
- [ ] Use `numactl` for pinning
- [ ] Monitor with `numastat`

## What does ignoring the cache cost?

Before the full benchmark, here are the four measurements from the sections above side by side.

![Four benchmarks from this post where the cache-friendly version is 5x to 50x faster](static/chart-access-patterns.svg)
*Blue is the cache-friendly version, orange is the same work with a worse layout or access order.*

Notice that none of the slow versions does more work. Each one only touches memory in an order the cache and the prefetcher can't help with.

## Benchmark: everything together

### C++ benchmark

```cpp
// cache_benchmark.cpp
// Compile: g++ -std=c++17 -O2 -pthread cache_benchmark.cpp -o cache_benchmark

#include <algorithm>
#include <atomic>
#include <chrono>
#include <iostream>
#include <random>
#include <thread>
#include <vector>

constexpr size_t N = 10'000'000;

// ============== False Sharing ==============
struct CountersBad {
    std::atomic<int64_t> a{0};
    std::atomic<int64_t> b{0};
};

struct CountersGood {
    alignas(64) std::atomic<int64_t> a{0};
    alignas(64) std::atomic<int64_t> b{0};
};

template<typename T>
auto bench_false_sharing() {
    T c;
    auto start = std::chrono::high_resolution_clock::now();

    std::thread t1([&]() {
        for (size_t i = 0; i < N; ++i)
            c.a.fetch_add(1, std::memory_order_relaxed);
    });
    std::thread t2([&]() {
        for (size_t i = 0; i < N; ++i)
            c.b.fetch_add(1, std::memory_order_relaxed);
    });

    t1.join();
    t2.join();
    return std::chrono::high_resolution_clock::now() - start;
}

// ============== Sequential vs Random ==============
auto bench_access_pattern() {
    std::vector<int64_t> arr(N);
    std::vector<size_t> indices(N);

    for (size_t i = 0; i < N; ++i) {
        arr[i] = i;
        indices[i] = i;
    }

    std::mt19937 rng(42);
    std::shuffle(indices.begin(), indices.end(), rng);

    int64_t sum = 0;

    // Sequential
    auto start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < N; ++i) sum += arr[i];
    auto seq_time = std::chrono::high_resolution_clock::now() - start;
    volatile int64_t sink = sum;  // use the result, or -O2 deletes the loop

    // Random
    sum = 0;
    start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < N; ++i) sum += arr[indices[i]];
    auto rand_time = std::chrono::high_resolution_clock::now() - start;
    sink = sum;

    return std::make_pair(seq_time, rand_time);
}

// ============== Row vs Column Major ==============
auto bench_matrix_traversal() {
    constexpr size_t SIZE = 4000;
    std::vector<std::vector<int64_t>> matrix(SIZE, std::vector<int64_t>(SIZE, 1));

    int64_t sum = 0;

    // Row-major
    auto start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < SIZE; ++i)
        for (size_t j = 0; j < SIZE; ++j)
            sum += matrix[i][j];
    auto row_time = std::chrono::high_resolution_clock::now() - start;
    volatile int64_t sink = sum;

    // Column-major
    sum = 0;
    start = std::chrono::high_resolution_clock::now();
    for (size_t j = 0; j < SIZE; ++j)
        for (size_t i = 0; i < SIZE; ++i)
            sum += matrix[i][j];
    auto col_time = std::chrono::high_resolution_clock::now() - start;
    sink = sum;

    return std::make_pair(row_time, col_time);
}

int main() {
    using ms = std::chrono::milliseconds;

    std::cout << "=== Cache Performance Benchmarks ===\n\n";

    // False sharing
    auto bad = bench_false_sharing<CountersBad>();
    auto good = bench_false_sharing<CountersGood>();
    std::cout << "1. False Sharing (2 threads, 10M increments each)\n";
    std::cout << "   Without padding: " << std::chrono::duration_cast<ms>(bad).count() << " ms\n";
    std::cout << "   With padding:    " << std::chrono::duration_cast<ms>(good).count() << " ms\n";
    std::cout << "   Speedup:         " << (double)bad.count() / good.count() << "x\n\n";

    // Access pattern
    auto [seq, rnd] = bench_access_pattern();
    std::cout << "2. Access Pattern (10M elements)\n";
    std::cout << "   Sequential: " << std::chrono::duration_cast<ms>(seq).count() << " ms\n";
    std::cout << "   Random:     " << std::chrono::duration_cast<ms>(rnd).count() << " ms\n";
    std::cout << "   Slowdown:   " << (double)rnd.count() / seq.count() << "x\n\n";

    // Matrix traversal
    auto [row, col] = bench_matrix_traversal();
    std::cout << "3. Matrix Traversal (4000x4000)\n";
    std::cout << "   Row-major:    " << std::chrono::duration_cast<ms>(row).count() << " ms\n";
    std::cout << "   Column-major: " << std::chrono::duration_cast<ms>(col).count() << " ms\n";
    std::cout << "   Slowdown:     " << (double)col.count() / row.count() << "x\n";
}
```

Typical output:

```text
=== Cache Performance Benchmarks ===

1. False Sharing (2 threads, 10M increments each)
   Without padding: 287 ms
   With padding:    48 ms
   Speedup:         5.98x

2. Access Pattern (10M elements)
   Sequential: 12 ms
   Random:     614 ms
   Slowdown:   51.2x

3. Matrix Traversal (4000x4000)
   Row-major:    38 ms
   Column-major: 298 ms
   Slowdown:     7.8x
```

### Go version

```go
package main

import (
    "fmt"
    "sync"
    "sync/atomic"
    "time"
)

const N = 10_000_000

type CountersBad struct {
    a int64
    b int64
}

type CountersGood struct {
    a int64
    _ [56]byte
    b int64
}

func main() {
    // False sharing
    var bad CountersBad
    var good CountersGood
    var wg sync.WaitGroup

    start := time.Now()
    wg.Add(2)
    go func() { defer wg.Done(); for i := 0; i < N; i++ { atomic.AddInt64(&bad.a, 1) } }()
    go func() { defer wg.Done(); for i := 0; i < N; i++ { atomic.AddInt64(&bad.b, 1) } }()
    wg.Wait()
    badTime := time.Since(start)

    start = time.Now()
    wg.Add(2)
    go func() { defer wg.Done(); for i := 0; i < N; i++ { atomic.AddInt64(&good.a, 1) } }()
    go func() { defer wg.Done(); for i := 0; i < N; i++ { atomic.AddInt64(&good.b, 1) } }()
    wg.Wait()
    goodTime := time.Since(start)

    fmt.Printf("False sharing: %v\n", badTime)
    fmt.Printf("With padding:  %v\n", goodTime)
    fmt.Printf("Speedup:       %.2fx\n", float64(badTime)/float64(goodTime))
}
```

This one only covers false sharing. On an Apple M4 Pro with Go 1.26.5 it prints:

```text
False sharing: 77.935542ms
With padding:  17.900125ms
Speedup:       4.35x
```

The pattern is the same as in C++, because the hardware doesn't care what language you use.

## Limitations and caveats

A few things this article doesn't cover:

- ARM is different. Apple M-series chips have 128-byte cache lines, not 64, and 16 KB pages, not 4 KB. The principles are the same, but padding sizes and TLB reach differ.
- Benchmarks vary. The numbers here are from an Intel i7. AMD, ARM, and different generations will show different ratios, so expect the same patterns with different multipliers.
- C, C++ and Go compilers keep struct fields in the order you declare them, so the layout is up to you. They do vectorize loops, and they delete loops whose result is never used. `-O2` vs `-O0` can change whether cache effects are visible.
- NUMA benchmarks assume the OS doesn't migrate your thread mid-run. In practice, it might.
- Hardware prefetchers have stride limits. Very long strides or complex patterns won't be detected.

If you want to measure these effects on your own hardware, compile with `-O2 -fno-omit-frame-pointer` and use `perf stat -e cache-misses` to see real cache behavior.

## References

- [What Every Programmer Should Know About Memory - Ulrich Drepper](https://people.freebsd.org/~lstewart/articles/cpumemory.pdf)
- [CPU Caches and Why You Care - Scott Meyers](https://www.aristeia.com/TalkNotes/ACCU2011_CPUCaches.pdf)
- [Gallery of Processor Cache Effects](http://igoro.com/archive/gallery-of-processor-cache-effects/)
- [False Sharing - Wikipedia](https://en.wikipedia.org/wiki/False_sharing)
- [MESI Protocol - Wikipedia](https://en.wikipedia.org/wiki/MESI_protocol)
- [NUMA Overview - ACM Queue](https://queue.acm.org/detail.cfm?id=2513149)
- [TLB in Paging - GeeksforGeeks](https://www.geeksforgeeks.org/translation-lookaside-buffer-tlb-in-paging/)
- [A few notes on cache lines in Go](https://g4s8.wtf/posts/go-cashlines/)
- [100 Go Mistakes: False Sharing](https://100go.co/92-false-sharing/)
