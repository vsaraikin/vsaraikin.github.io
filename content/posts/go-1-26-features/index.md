---
title: "Go 1.26: Everything That Ships in February 2026"
date: 2026-02-01
lastmod: 2026-12-01
draft: false
description: "Green Tea GC is now default, cgo is 30% faster, new(expr) works, SIMD lands as an experiment, and 20+ go fix modernizers can rewrite your code. The full breakdown."
tags: ["go"]
---

Go 1.26 is a major runtime and tooling release. Green Tea GC is now the default, cgo overhead dropped around 30%, `io.ReadAll` got about twice as fast, and `go fix` now includes over 20 modernizers.

## Green Tea GC is now the default

The experimental garbage collector from Go 1.25 is now enabled for everyone. If you didn't opt into `GOEXPERIMENT=greenteagc` before, you get it automatically now.

Instead of scanning individual objects scattered across the heap, Green Tea scans entire 8 KiB memory pages. Memory access becomes contiguous, with far less pointer-chasing, so CPU prefetching works.

In practice:

- 10-40% reduction in GC CPU overhead, depending on workload
- Additional ~10% improvement on CPUs with AVX-512 (Intel Ice Lake+, AMD Zen 4+), thanks to vectorized scanning
- Programs that spend 10% of time in GC can expect 1-4% total CPU savings

To opt out (the release notes say this setting is expected to be removed in Go 1.27):

```bash
GOEXPERIMENT=nogreenteagc go build ./...
```

If your service has significant GC pressure, this is the single biggest performance win in 1.26, and you get it for free.

## Faster cgo: 30% less overhead

The runtime eliminated `_Psyscall`, a state that a P (a scheduler processor) was switched into for the duration of a syscall or cgo call. The release notes say the baseline overhead of a cgo call dropped by about 30%.

I measured a call to a trivial C function (`int add(int, int)`) on an Apple M4 Pro with Go 1.25.1 and Go 1.26.5:

```text
BenchmarkCgoCall-14    23.6ns → 15.4ns    (-35%)
```

If you call into C libraries heavily (FFI-heavy crypto, database drivers, media processing), this adds up. If you don't use cgo, you won't notice.

## Size-specialized allocation (opt-in)

Go 1.26 includes size-specialized memory allocation routines for small objects (up to 512 bytes), but they are off by default. You enable them with `GOEXPERIMENT=sizespecializedmalloc`. With the experiment on, the compiler calls a function tuned for the object's size class instead of routing every allocation through a single universal `mallocgc`.

The feature became the default in Go 1.27. The [Go 1.27 release notes](https://go.dev/doc/go1.27) say it cuts the cost of some small allocations by up to 30%, with an expected ~1% overall improvement in allocation-heavy programs.

## `new(expr)`: pointers to values

The `new` built-in used to only accept a type: `new(int)` returned a `*int` pointing to zero. Now it accepts expressions:

```go
p := new(42)       // *int pointing to 42
s := new([]int{1, 2, 3})  // *[]int

// Where it actually matters: optional fields in structs
type Config struct {
    Timeout *int `json:"timeout,omitempty"`
}

c := Config{
    Timeout: new(30),  // Before: func intPtr(i int) *int { return &i }
}
```

This eliminates the single most common helper function in Go codebases, the one-liner that takes a value and returns a pointer to it. Every project has `func ptr[T any](v T) *T { return &v }` somewhere, and now you don't need it.

## Self-referential generic types

The restriction that a generic type couldn't reference itself in its type parameter list is gone:

```go
type Ordered[T Ordered[T]] interface {
    Less(T) bool
}

type Tree[T Ordered[T]] struct {
    nodes []T
}
```

This enables patterns like F-bounded polymorphism, which is common in Java and Scala and was previously impossible in Go generics. It's useful for builder patterns, comparable interfaces, and recursive data structures.

## `go fix`: rebuilt from scratch

The old `go fix` was a graveyard of obsolete refactoring rules from the Go 1.0 era, and nobody used it.

In 1.26, `go fix` is rebuilt on the same analysis framework as `go vet`, but with a different purpose: safe, automatic code modernization. It ships over 20 analyzers that update your code to use newer language features and stdlib APIs.

For example, it replaces manual loops with `slices.Contains`:

```go
// Before go fix
func find(s []int, x int) bool {
    for _, v := range s {
        if x == v {
            return true
        }
    }
    return false
}

// After go fix
func find(s []int, x int) bool {
    return slices.Contains(s, x)
}
```

Run `go fix` and review the diff:

```bash
go fix ./...
```

Unlike `go vet`, which looks for bugs, these fixes only modernize code, so they're safe to apply automatically.

## `io.ReadAll`: 2x faster

`io.ReadAll` now reads into a series of exponentially growing chunks and copies them once into a right-sized slice, instead of repeatedly growing a single slice with `append`. The release notes say it is often about 2x faster and typically allocates around half as much memory.

Reading 64 KiB from a plain `io.Reader`, measured on an Apple M4 Pro with Go 1.25.1 and Go 1.26.5:

```text
ReadAll/65536-14    25,000ns → 12,400ns       (-50%)
memory:             284,993B/op → 138,176B/op  (-52%)
```

Nearly every Go program reads HTTP response bodies, file contents, or subprocess output, so this helps everywhere with zero code changes.

## Experimental: SIMD instructions

`simd/archsimd` gives direct access to architecture-specific vector operations. Currently AMD64 only, with 128-bit, 256-bit, and 512-bit types.

```go
//go:build goexperiment.simd

import "simd/archsimd"

if archsimd.X86.AVX512() {
    va := archsimd.LoadFloat32x16Slice(a[i : i+16])
    vb := archsimd.LoadFloat32x16Slice(b[i : i+16])
    vSum := va.Add(vb)
    vSum.StoreSlice(result[i : i+16])
}
```

Enable with `GOEXPERIMENT=simd`. This is the first time Go provides explicit SIMD access without CGo or assembly stubs. It's early days, but it's a significant change of direction for the language.

## Experimental: goroutine leak detection

A new pprof profile type detects goroutines blocked indefinitely on unreachable synchronization objects:

```go
// This leaks goroutines — now detectable
func processItems(items []Item) ([]Result, error) {
    ch := make(chan result)
    for _, item := range items {
        go func() {
            res, err := process(item)
            ch <- result{res, err}
        }()
    }
    for range len(items) {
        r := <-ch
        if r.err != nil {
            return nil, r.err  // Early return — remaining goroutines leak
        }
    }
    // ...
}
```

Enable with `GOEXPERIMENT=goroutineleakprofile` and access it via `/debug/pprof/goroutineleak`. It's expected to become the default in Go 1.27.

## Experimental: `runtime/secret`

`runtime/secret` securely erases sensitive data after use. It zeroes registers, stack, and new heap allocations:

```go
//go:build goexperiment.runtimesecret

import "runtime/secret"

secret.Do(func() {
    privKey, _ := ecdh.P256().GenerateKey(rand.Reader)
    shared, _ := privKey.ECDH(peerPubKey)
    sessionKey = deriveKey(shared)
    // privKey and shared are securely erased after Do() returns
})
```

It works on AMD64 and ARM64 on Linux only, and it's meant for cryptographic applications where key material must not linger in memory.

## Post-quantum crypto enabled by default

TLS connections now use hybrid post-quantum key exchanges (`SecP256r1MLKEM768`, `SecP384r1MLKEM1024`) by default. You don't need to change any code, because `crypto/tls` negotiates them automatically.

Also new is the `crypto/hpke` package, which implements Hybrid Public Key Encryption (RFC 9180).

Disable post-quantum if needed: `GODEBUG=tlssecpmlkem=0`.

## Some crypto APIs now ignore the random `io.Reader`

In Go 1.26, several crypto APIs keep the `io.Reader` argument for compatibility but ignore it and always use `crypto/rand.Reader`:

```go
// In Go 1.26 these APIs use crypto/rand.Reader internally.
key, _ := ecdsa.GenerateKey(elliptic.P256(), nil)
```

For deterministic testing, use the new `testing/cryptotest.SetGlobalRandom(t, seed)`.

## Everything else

- Unformatted `fmt.Errorf` calls (`fmt.Errorf("failed")`) now allocate as little as `errors.New`: one allocation instead of two. On an Apple M4 Pro the call went from 29.9 ns in Go 1.25.1 to 12.2 ns in Go 1.26.5, against 9.9 ns for `errors.New`.
- On 64-bit platforms, the runtime randomizes the heap base address at startup. This is security hardening against address prediction attacks in cgo programs.
- `os.Process.WithHandle` gives access to the underlying process handle (pidfd on Linux 5.4+, handle on Windows) for reliable process management.
- With `signal.NotifyContext`, the signal that triggered cancellation is now available via `context.Cause(ctx)`.
- `net.Dialer` gets typed methods with context support: `DialTCP`, `DialUDP`, `DialIP`, `DialUnix`.
- `netip.Prefix.Compare` lets you sort IP prefixes with `slices.SortFunc(prefixes, netip.Prefix.Compare)`.
- `testing.T.ArtifactDir()` returns a dedicated directory for test output files, accessible via the `-artifacts` flag.
- `image/jpeg` has a new encoder/decoder that's faster and more accurate. Output may differ bit-for-bit from previous versions.
- The pprof web UI (`-http` flag) now defaults to flame graph view instead of the old graph.

Platform notes:

- Last release supporting macOS 12 Monterey (1.27 requires Ventura)
- 32-bit `windows/arm` removed
- `linux/riscv64` now supports the race detector
- WebAssembly heap management uses smaller increments, which saves a significant amount of memory for small heaps

## References

- [Go 1.26 Release Notes](https://go.dev/doc/go1.26)
- [The Green Tea Garbage Collector](https://go.dev/blog/greenteagc)
