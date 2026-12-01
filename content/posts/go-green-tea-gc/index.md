---
title: "Green Tea GC: How Go 1.26 Cuts Garbage Collection Overhead by Up to 40%"
date: 2026-02-01
lastmod: 2026-12-01
draft: false
description: "Go's new default garbage collector works with memory pages instead of individual objects. Here's how the algorithm works, why cache locality matters for GC, and when it won't help."
tags: ["go", "performance", "garbage-collection"]
---

Go's garbage collector spends over 85% of its CPU time in a single loop, the mark phase scan loop. More than a third of _that_ time goes to stalling on memory, because the collector touches the heap in an order the CPU cache can't keep up with.

Go 1.26 ships [Green Tea](https://go.dev/blog/greenteagc) as the default garbage collector. It changes one thing about how marking works, and that change cuts GC overhead by 10-40% depending on your workload.

## What's wrong with the current GC

Go uses a [concurrent, tri-color mark-sweep collector](https://go.dev/blog/ismmkeynote). During the mark phase, it traverses the heap as a graph where objects are nodes and pointers are edges. Starting from root objects (stack variables, globals), it follows every pointer and marks each reachable object as "alive."

The trouble is the access pattern this produces. When the collector dequeues an object from its work list, it reads that object's memory to find pointers to other objects. Those objects live somewhere else in the heap, so the collector jumps there, reads that memory, finds more pointers, and jumps again.

Each jump is likely a cache miss. The heap is large, gigabytes in production services, and the objects you're jumping between are scattered across different memory pages. On current server CPUs the L1 data cache is 32-48 KB per core and L2 is 1-2 MB. Your heap is 2 GB.

As a result, at least 35% of the time spent marking is stalled waiting for memory. The processor sits idle while data loads from L3 or main RAM.

The existing collector uses a LIFO stack (depth-first traversal), which makes locality worse: each dequeued object is likely far from the previous one. The CPU prefetcher can't help because there's no predictable pattern.

## How Green Tea fixes it

The difference between the two approaches comes down to what sits in the work queue:

![Old GC vs Green Tea scanning approach](static/old-gc-vs-green-tea.svg)
*The old collector takes one object at a time from scattered pages, while Green Tea takes a page and sweeps its marked objects in one pass.*

The old collector jumps between random pages chasing individual object pointers. Green Tea batches objects by page and scans them contiguously.

Green Tea makes one structural change: the work list contains memory pages instead of objects.

The collector tracks 8 KiB spans, contiguous chunks of memory that hold same-sized objects. When a goroutine scanning the heap finds a pointer to an object, it marks that object within its span and enqueues the entire span (if not already queued).

While a span sits in the queue waiting to be processed, more objects on that same span may get marked. By the time a worker dequeues the span, there may be 5, 10, or 50 objects to scan, all adjacent in memory and fitting in the same cache lines.

### The algorithm step by step

The full cycle, from dequeuing a page to enqueuing newly discovered pages, looks like this:

![Green Tea GC algorithm: dequeue page, scan objects, enqueue new pages](static/green-tea-algorithm.svg)
*One trip around the loop: a span leaves the queue, its gray objects are scanned, and the pages they point to are queued.*

Each object gets two metadata bits:

| Gray | Black | Meaning                             |
| ---- | ----- | ----------------------------------- |
| 0    | 0     | White: unreached, possibly garbage  |
| 1    | 0     | Gray: found, waiting to be scanned  |
| 1    | 1     | Black: scanned, definitely alive    |

When a worker dequeues a span:

1. It computes the difference between gray and black bits. This identifies the objects that need scanning (gray but not yet black).
2. It copies gray bits to black bits, which marks everything as scanned.
3. It scans each identified object: reads its memory, follows pointers, and sets gray bits on target objects in their respective spans.

Because all objects in a span have the same size and are laid out contiguously, scanning them is a sequential memory sweep, which is exactly what CPU prefetchers are designed to accelerate.

### FIFO, not LIFO

The existing GC uses a LIFO stack (depth-first). Green Tea uses a FIFO queue (breadth-first), because FIFO gives spans more time to accumulate marked objects. If you process a span immediately after one object is marked (LIFO behavior), you scan that one object, miss the other 49 on the same span that would have been marked a few microseconds later, and have to re-enqueue the span when those objects are found.

FIFO lets spans "ripen." By the time a span reaches the front of the queue, it typically has more objects marked, so each cache-friendly sweep does more work.

### Single-object optimization

Some spans never accumulate multiple objects. In pathological cases like deeply linked trees or sparse heaps, a span might have only one marked object when dequeued.

Green Tea handles this with a fast path: it tracks the first marked object as a "representative" and sets a "hit" flag when a second object on the same span is marked. If the hit flag is never set, the worker skips the bitmap scan and processes the single object directly. The Go team says this reduces regressions on such heaps but doesn't completely eliminate them.

## AVX-512: hardware-accelerated scanning

On CPUs with AVX-512 support (Intel Ice Lake+, AMD Zen 4+), Green Tea uses vector instructions to process an entire span in a few straight-line instructions.

All of a span's metadata fits in two 512-bit registers. The scan kernel expands the gray-but-not-black object bitmap into a one-bit-per-word bitmap with the `VGF2P8AFFINEQB` instruction (from the GFNI extension), ANDs it with the span's pointer bitmap, and then collects the pointers 64 bytes of memory at a time with `VPCOMPRESSQ`.

This gives an additional ~10% reduction in GC overhead on top of the base Green Tea improvement. Go 1.25 shipped without this; Go 1.26 includes it.

The vector code only became possible because of the data structure change. The old per-object scanning loop had irregular memory access, which ruled out SIMD. By switching to page-level scanning, the Go team made the access pattern regular enough for vector hardware to help.

## What the numbers look like

From the Go team's benchmarks and community reports, here's where Green Tea helps:

- GC-heavy microbenchmarks: 10-50% reduction in GC CPU time
- tile38 (geospatial database): 35% reduction in GC overhead
- L1/L2 cache misses during GC: cut in half
- Programs spending 10% of CPU in GC: 1-4% total CPU savings
- With AVX-512: additional ~10% on top

And where it doesn't:

- [DoltHub](https://www.dolthub.com/blog/2025-09-26-greentea-gc-with-dolt/) (SQL database engine): no measurable improvement, slight regression in mark time
- bleve-index (search indexer): "performance overall is a wash." Its low-fanout binary tree with frequent rotations scatters objects across spans, and half of all span scans cover a single object
- Programs with minimal GC pressure: no change (you can't optimize what isn't running)

The Go team is direct about this. Green Tea rests on the hypothesis that enough objects accumulate on a page to pay for the accumulation, and some workloads only ever give it one object per page at a time.

If your heap is a large graph of tiny objects with no spatial correlation, each object on a different page, Green Tea performs about the same as the old collector, or slightly worse. The single-object optimization limits the regression, but there's nothing to gain.

## When Green Tea matters for your code

Green Tea helps most when:

- Your service has significant GC pressure. Check with `GODEBUG=gctrace=1` or `runtime/metrics`. If GC is <5% of CPU, the improvement is negligible.
- Your heap has spatial locality, meaning objects allocated together tend to reference each other. This is the common case for request-scoped allocations, protobufs, JSON structs, and most business logic.
- You're running on modern hardware. AVX-512 capable CPUs get the biggest win.

Green Tea helps less when:

- Your heap is a sparse graph. Tree structures with nodes scattered across the heap won't benefit much.
- You've already minimized allocations. If you've done the work to make objects stack-allocated or pooled, there's less heap for the GC to scan.
- Your bottleneck is sweep, not mark. Green Tea only changes marking, so the 10% of GC time spent sweeping is unaffected.

## How to use it

In Go 1.26, Green Tea is the default. You don't need to do anything.

To opt out (the release notes say this setting is expected to be removed in Go 1.27):

```bash
GOEXPERIMENT=nogreenteagc go build ./...
```

To measure the difference on your workload:

```bash
# Build with and without Green Tea
GOEXPERIMENT=nogreenteagc go test -bench=. -benchmem ./... > old.txt
go test -bench=. -benchmem ./... > new.txt
benchstat old.txt new.txt

# Or check GC traces directly
GODEBUG=gctrace=1 ./your-service 2>&1 | grep 'gc '
```

Look at the percentage field in the gctrace output (the `N%` right after the `@Ns` timestamp), which is the share of time spent in GC since program start, and compare it between builds.

## What it means for Go's runtime

Green Tea is the first major GC algorithm change since [Go 1.5 introduced the concurrent collector](https://go.dev/blog/go15gc) in 2015. Instead of moving to a different collection strategy (generational, regional, compacting), the Go team kept the same mark-sweep foundation and changed _how_ it traverses memory.

That's a very Go approach: the same algorithm, made aware of the hardware it runs on.

Go's runtime is increasingly shaped by CPU cache behavior: Green Tea for the GC, `CacheLinePad` for false sharing, struct layout affecting allocation patterns. If you write performance-sensitive Go code, you now need to understand cache lines.

## References

- [The Green Tea Garbage Collector](https://go.dev/blog/greenteagc): official Go blog post by Michael Knyszek and Austin Clements
- [runtime: green tea garbage collector](https://github.com/golang/go/issues/73581): GitHub tracking issue with full design details
- [Getting to Go: The Journey of Go's Garbage Collector](https://go.dev/blog/ismmkeynote): history of Go's GC from Rick Hudson's 2018 keynote
- [Go GC: Prioritizing low latency and simplicity](https://go.dev/blog/go15gc): the Go 1.5 concurrent GC introduction
- [We tried Green Tea GC and it didn't help](https://www.dolthub.com/blog/2025-09-26-greentea-gc-with-dolt/): DoltHub's real-world experience with Green Tea
- [Go 1.26 Release Notes](https://go.dev/doc/go1.26): official release notes
