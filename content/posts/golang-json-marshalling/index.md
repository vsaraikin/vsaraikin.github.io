---
title: "Go JSON Performance Showdown: Benchmarking the Fastest Libraries"
date: 2025-10-08
lastmod: 2026-12-01
draft: false
description: "A benchmark comparison of 7 JSON libraries for Go, from the standard library to code generation and parse-only parsers, plus a look at why they are fast."
tags: ["go", "performance", "benchmarks"]
---

JSON serialization is everywhere in Go: REST APIs, config files, data pipelines, message queues. For most applications, `encoding/json` from the standard library works fine. But when you're processing millions of requests per second or dealing with large payloads, JSON becomes a bottleneck.

This post covers 8 of the fastest JSON libraries for Go and benchmarks 7 of them. simdjson-go needs an x86 CPU with AVX2, so it doesn't run on the Apple Silicon machine I used. The post explains why these libraries are fast and shows the numbers, so you can pick one for your use case.

## The contenders

| Library                                                 | Type             | Key Feature                                   |
| ------------------------------------------------------- | ---------------- | --------------------------------------------- |
| **encoding/json**                                       | Standard Library | Baseline, most compatible                     |
| **[sonic](https://github.com/bytedance/sonic)**         | Reflection + JIT | JIT compilation + SIMD instructions           |
| **[go-json](https://github.com/goccy/go-json)**         | Reflection       | Optimized reflection with minimal allocations |
| **[jsoniter](https://github.com/json-iterator/go)**     | Reflection       | Drop-in replacement, configurable modes       |
| **[segmentio](https://github.com/segmentio/encoding)**  | Reflection       | Clean API, high performance                   |
| **[easyjson](https://github.com/mailru/easyjson)**      | Code Generation  | Pre-generated marshaling code                 |
| **[fastjson](https://github.com/valyala/fastjson)**     | Parse-only       | Zero-allocation parser, no structs            |
| **[simdjson-go](https://github.com/minio/simdjson-go)** | Parse-only       | SIMD-accelerated parsing (port of simdjson), amd64 only |

## Why are they fast?

### 1. Code generation (easyjson)

Instead of using reflection at runtime, `easyjson` generates specialized `MarshalJSON` and `UnmarshalJSON` methods for your structs ahead of time. You run the generator before the build and commit its output.

The standard library approach:

```go
// encoding/json uses reflection to discover struct fields at runtime
json.Marshal(user) // inspects User type every time
```

The easyjson approach:

```go
// Pre-generated code, no reflection
func (u *User) MarshalJSON() ([]byte, error) {
    // Generated code specific to User struct
}
```

### 2. JIT compilation + SIMD (sonic)

ByteDance's `sonic` uses just-in-time compilation to generate native machine code specialized for your Go types. It also uses SIMD (Single Instruction, Multiple Data) instructions to process multiple bytes in parallel.

By default, code processes 1 byte at a time. With SIMD it processes 16-32 bytes simultaneously.

When scanning for escape characters (`"`, `\`, etc.) or validating UTF-8, SIMD does 16 comparisons in one CPU instruction.

The JIT is amd64 only. On arm64, sonic v1.14.1 (the version benchmarked here) runs its encoder in an interpreter and uses a non-JIT decoder. It still calls NEON assembly for the low-level routines, and it needs Go 1.20 to 1.25 to do so. On other Go versions it falls back to `encoding/json`.

### 3. Optimized reflection (go-json, jsoniter, segmentio)

These libraries still use reflection but optimize the common paths:

- Type caching: reflection metadata is cached per type
- Inline fast paths: special cases for primitive types (int, string, bool)
- Fewer allocations: buffers are reused and intermediate copies avoided
- Fast string handling: go-json and jsoniter are pure Go and use lookup tables for escaping. segmentio calls assembly helpers from `segmentio/asm` for things like key lookup and base64

go-json (goccy):

```go
// Caches encoder/decoder per type
encoder := gojson.NewEncoder(w)
encoder.Encode(user) // fast path for known types
```

jsoniter:

```go
// Configurable performance modes
// Pick one
var json = jsoniter.ConfigFastest // no HTML escaping, floats rounded to 6 digits
var json = jsoniter.ConfigCompatibleWithStandardLibrary // same output as encoding/json
```

### 4. Parse-only libraries (fastjson, simdjson-go)

If you only need to read JSON (not marshal Go structs), parse-only libraries are very fast.

fastjson:

- Zero allocations for parsing
- No reflection, no struct binding
- Access fields via getter API

```go
var p fastjson.Parser
v, _ := p.Parse(`{"name":"Alice","age":30}`)
name := v.GetStringBytes("name")  // []byte("Alice"), no allocation
age := v.GetInt("age")            // 30
```

simdjson-go:

- Port of the C++ simdjson library
- Uses SIMD for parallel byte scanning
- Its README reports gigabytes per second
- Requires AVX2 and CLMUL, so amd64 only. On arm64 `simdjson.Parse` returns an "Unsupported platform" error

You get fast reads, but no struct marshaling.

## Benchmark results

I ran the benchmarks on three struct types:

1. Simple: 3 fields (int, string, int)
2. Nested: 8 fields including slices, maps, timestamps
3. Complex: deeply nested with relationships

Test environment: Apple M4 Pro, Go 1.25.1, `-benchtime=2s`

Two things follow from running on arm64. simdjson-go is not in the tables because it can't parse anything here. The sonic rows measure its arm64 path, without the JIT.

easyjson generates code per struct, so for the slices the benchmark uses a small helper (`easyjson_slice.go`) that does what easyjson's generated slice code would do. Every library gets the same payload.

### Marshal performance

```text
Simple Struct (100 objects):
Library         ns/op     B/op     allocs   Relative
easyjson        3,836     4,871    8        4.5x
jsoniter        6,184     16,935   102      2.8x
sonic           12,434    17,339   103      1.4x
go-json         12,625    16,934   102      1.4x
segmentio       16,330    20,134   202      1.1x
stdlib          17,295    16,943   102      1.0x

Nested Struct (100 objects):
Library         ns/op     B/op     allocs   Relative
easyjson        34,849    28,190   311      3.1x
jsoniter        55,607    116,104  802      2.0x
sonic           76,314    121,096  804      1.4x
go-json         83,500    116,246  802      1.3x
segmentio       102,747   127,281  902      1.1x
stdlib          109,619   117,728  803      1.0x

Complex Struct (50 objects):
Library         ns/op     B/op     allocs   Relative
easyjson        65,219    75,418   412      3.7x
jsoniter        88,375    168,481  753      2.8x
sonic           135,941   174,951  755      1.8x
go-json         163,579   168,973  753      1.5x
segmentio       212,422   177,991  803      1.2x
stdlib          244,520   172,443  754      1.0x
```

Here are the same numbers as a chart.

![Marshal time per library for the simple, nested and complex payloads](static/chart-json-marshal.svg)
*Marshal time per call. easyjson and jsoniter lead on every payload, and the other three stay within 1.8x of `encoding/json`.*

### Unmarshal performance

```text
Simple Struct (100 objects):
Library         ns/op     B/op     allocs   Relative
fastjson        3,526     0        0        7.7x
easyjson        11,833    4,384    201      2.3x
go-json         14,223    9,969    201      1.9x
segmentio       15,381    1,056    100      1.8x
sonic           18,231    10,779   203      1.5x
jsoniter        21,527    12,570   737      1.3x
stdlib          27,228    1,224    103      1.0x

Nested Struct (100 objects):
Library         ns/op     B/op     allocs   Relative
fastjson        14,466    2        0        9.3x
easyjson        60,392    60,369   1,401    2.2x
segmentio       74,458    55,441   1,300    1.8x
go-json         78,683    96,153   1,401    1.7x
sonic           80,626    100,991  1,403    1.7x
jsoniter        98,393    86,246   2,674    1.4x
stdlib          134,908   55,650   1,304    1.0x

Complex Struct (50 objects):
Library         ns/op     B/op     allocs   Relative
fastjson        38,861    19       0        8.7x
easyjson        147,621   173,411  2,451    2.3x
segmentio       176,794   76,489   2,200    1.9x
sonic           177,550   197,207  2,253    1.9x
go-json         178,257   191,815  2,251    1.9x
jsoniter        234,738   164,307  5,818    1.4x
stdlib          339,197   76,769   2,205    1.0x
```

![Unmarshal time per library for the simple, nested and complex payloads](static/chart-json-unmarshal.svg)
*Unmarshal time per call. fastjson only parses and never fills a struct, so its bar isn't comparable with the rest.*

Notice that every struct-binding library lands between 1.3x and 2.3x faster than `encoding/json`. The large jump comes from not building Go structs at all, which is what fastjson does.

## Running the benchmark yourself

```bash
cd content/posts/golang-json-marshalling/json-benchmark
./run.sh
```

For easyjson support:

```bash
go install github.com/mailru/easyjson/...@latest
easyjson -all models.go
```

> Performance varies by workload, so benchmark with your actual data structures.

Me personally, I use `easyjson` because I like the balance of speed and type safety.
