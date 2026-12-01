---
title: "Go's unsafe Package: Power, Peril, and Practical Patterns"
date: 2025-10-29
lastmod: 2026-12-01
draft: false
description: "A deep dive into Go's unsafe package: what it is, how it works, when to use it, and why you probably shouldn't."
tags: ["go", "systems"]
---

Go is a safe language. The compiler catches type mismatches, the runtime prevents buffer overflows, and the garbage collector manages memory.

The `unsafe` package lets you bypass all of those guarantees. It gives you raw memory access, pointer arithmetic, and the ability to reinterpret any bytes as any type.

This post covers what `unsafe` does, how it works under the hood, and when it's worth the risk.

## What is unsafe?

The [`unsafe`](https://pkg.go.dev/unsafe) package provides three things:

1. `unsafe.Pointer`, a pointer that can point to any type
2. Type functions: `Sizeof`, `Alignof`, `Offsetof`
3. Memory functions: `Add` and `Slice` (Go 1.17+), `String`, `SliceData` and `StringData` (Go 1.20+)

That's the whole package.

```go
import "unsafe"

// Convert any pointer to unsafe.Pointer
var x int = 42
ptr := unsafe.Pointer(&x)

// Convert unsafe.Pointer to any pointer type
y := *(*float64)(ptr) // Reinterpret int bits as float64
```

The package exists because sometimes you need to:

- Talk to C code via cgo
- Implement low-level data structures
- Squeeze out every last nanosecond of performance

## The types

### unsafe.Pointer

`unsafe.Pointer` is the escape hatch from Go's type system. Four conversions are allowed:

```go
// 1. Any pointer → unsafe.Pointer
var x int = 42
p := unsafe.Pointer(&x)

// 2. unsafe.Pointer → any pointer
f := (*float64)(p)

// 3. unsafe.Pointer → uintptr (for arithmetic)
addr := uintptr(p)

// 4. uintptr → unsafe.Pointer (dangerous!)
p2 := unsafe.Pointer(addr)
```

The first two are useful. The last two are dangerous.

### uintptr and the garbage collector

`uintptr` is just an integer. It holds a memory address, but the garbage collector doesn't know that.

```go
// DANGEROUS: Don't do this
ptr := unsafe.Pointer(&x)
addr := uintptr(ptr)  // Now it's just a number
// Nothing keeps x alive here, and its address may change!
ptr2 := unsafe.Pointer(addr)  // May point to garbage
```

Go's garbage collector doesn't move heap objects today, but the runtime does move goroutine stacks when they grow, and a `uintptr` doesn't keep its object alive. If you store an address in a `uintptr`, the runtime won't update it and the GC won't treat it as a reference, so the pointer you rebuild from it can be invalid.

The rule: never store `uintptr` in a variable. Convert back to `unsafe.Pointer` in the same expression.

```go
// CORRECT: Same expression
nextField := unsafe.Pointer(uintptr(ptr) + offset)

// WRONG: Stored in variable
addr := uintptr(ptr)  // GC can invalidate this
// ... any code here ...
nextField := unsafe.Pointer(addr)  // Undefined behavior
```

## The functions

### Sizeof, Alignof, Offsetof

These are compile-time constants, so they have no runtime cost.

```go
type User struct {
    ID   int64
    Name string
    Age  int32
}

unsafe.Sizeof(User{})      // 32 (on 64-bit)
unsafe.Alignof(User{})     // 8
unsafe.Offsetof(User{}.Age) // 24
```

![Memory layout of the User struct on a 64-bit platform: 32 bytes, Age at offset 24, 4 bytes of trailing padding](static/chart-user-layout.svg)
*`User` in memory. The 4 bytes after `Age` are padding that rounds the struct up to its 8-byte alignment.*

`Offsetof` is useful for accessing struct fields by offset:

```go
func getAge(u *User) int32 {
    ptr := unsafe.Pointer(u)
    agePtr := unsafe.Add(ptr, unsafe.Offsetof(u.Age))
    return *(*int32)(agePtr)
}
```

### unsafe.Add

Pointer arithmetic without the `uintptr` dance:

```go
next := unsafe.Add(ptr, 8)
```

It's cleaner and safer than the old `unsafe.Pointer(uintptr(ptr) + 8)` pattern, and the compiler can verify it.

### unsafe.Slice

Create a slice from a pointer and length:

```go
slice := unsafe.Slice((*byte)(ptr), length)
```

### unsafe.String, unsafe.StringData

Create strings from bytes and vice versa:

```go
// Bytes → String (zero-copy)
b := []byte("hello")
s := unsafe.String(&b[0], len(b))

// String → underlying bytes pointer
ptr := unsafe.StringData(s)
```

Since strings are immutable, you must not modify the bytes after creating a string from them.

### unsafe.SliceData (Go 1.20+)

Get the underlying array pointer from a slice:

```go
s := []int{1, 2, 3}
ptr := unsafe.SliceData(s)  // *int pointing to first element
```

## The six valid patterns

The [Go documentation specifies exactly six valid patterns](https://pkg.go.dev/unsafe#Pointer) for `unsafe.Pointer`. Everything else is undefined behavior.

### Pattern 1: type conversion

Convert between pointer types with compatible memory layouts:

```go
// int64 and float64 have same size
var i int64 = 0x4059000000000000
f := *(*float64)(unsafe.Pointer(&i))
fmt.Println(f)  // 100.0
```

The requirement is that T2 is no larger than T1 and that the two share an equivalent memory layout.

### Pattern 2: unsafe.Pointer → uintptr (one way)

```go
// Fine for printing or logging an address
fmt.Printf("%#x\n", uintptr(unsafe.Pointer(&x)))
```

The result is a plain integer. You can't turn it back into a pointer later.

### Pattern 3: unsafe.Pointer → uintptr → unsafe.Pointer with arithmetic (same expression)

```go
// Advance pointer by offset
p := unsafe.Pointer(uintptr(ptr) + offset)
```

Both conversions must be in the same expression, with nothing stored in a variable in between.

### Pattern 4: syscall arguments

The compiler has special handling for syscalls:

```go
// Compiler keeps the object alive during syscall
syscall.Syscall(syscall.SYS_READ, uintptr(fd), uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
```

You cannot store the `uintptr` in a variable first.

### Pattern 5: calling reflect.Value.Pointer() or UnsafeAddr()

```go
// Must convert immediately in same expression
p := (*int)(unsafe.Pointer(reflect.ValueOf(&x).Pointer()))
```

### Pattern 6: reflect.SliceHeader and reflect.StringHeader

```go
var s string
hdr := (*reflect.StringHeader)(unsafe.Pointer(&s))
hdr.Data = uintptr(unsafe.Pointer(p))
hdr.Len = n
```

The headers are only valid when they point at a real slice or string, as above. Both types are deprecated now. New code should use `unsafe.String`, `unsafe.StringData`, `unsafe.Slice` and `unsafe.SliceData`.

`unsafe.Add` and `unsafe.Slice` are functions with their own rules, so they aren't on this list. They replace patterns 3 and 6 in new code.

## Zero-copy string conversion

The most common use of `unsafe` is converting between `string` and `[]byte` without allocation.

### The problem

Standard conversion copies data:

```go
s := "hello"
b := []byte(s)  // Allocates new []byte, copies 5 bytes

b2 := []byte("hello")
s2 := string(b2)  // Allocates new string, copies 5 bytes
```

For large strings in hot paths, this hurts performance.

### The solution

```go
// String → []byte (zero-copy, READ-ONLY!)
func StringToBytes(s string) []byte {
    return unsafe.Slice(unsafe.StringData(s), len(s))
}

// []byte → String (zero-copy)
func BytesToString(b []byte) string {
    return unsafe.String(unsafe.SliceData(b), len(b))
}
```

### Compiler optimization

The compiler already skips the copy in some cases:

```go
// No copy: the string is only used for a comparison or a map lookup
if string(b) == want { /* ... */ }
v := m[string(b)]

// No copy since Go 1.22: the slice is never modified and doesn't escape
bb := []byte(s)
for _, c := range bb { /* ... */ }
```

A plain `s := string(b)` that you keep using still allocates and copies. I checked these with a 1 KB input on Go 1.26.5: the first three report 0 allocs/op, the last one reports 1. Check if your code benefits before reaching for `unsafe`.

### Don't modify the bytes

Never modify a byte slice obtained from a string:

```go
s := "hello"
b := StringToBytes(s)
b[0] = 'H'  // UNDEFINED BEHAVIOR!
```

Strings are immutable, and the bytes might live in read-only memory. Modifying them can crash your program or corrupt memory silently.

## How real projects use unsafe

### fasthttp

[fasthttp](https://github.com/valyala/fasthttp) is built around zero-allocation patterns. Its README cites a production deployment serving up to 200K requests per second per physical server.

```go
// From fasthttp: zero-copy string conversion
func b2s(b []byte) string {
    return unsafe.String(unsafe.SliceData(b), len(b))
}

func s2b(s string) []byte {
    return unsafe.Slice(unsafe.StringData(s), len(s))
}
```

They use `unsafe` throughout for:

- Converting request/response bodies without copying
- Reusing buffers across requests
- Avoiding allocations in hot paths

### Standard library

Go's standard library uses `unsafe` too:

- reflect uses it to implement type introspection
- sync/atomic uses it to implement `atomic.Value` and `atomic.Pointer[T]`
- runtime obviously needs raw memory access
- strings.Builder uses `unsafe` internally for efficiency

```go
// From strings.Builder
func (b *Builder) String() string {
    return unsafe.String(unsafe.SliceData(b.buf), len(b.buf))
}
```

### Protocol Buffers

Libraries like [molecule](https://github.com/richardartoul/molecule) use `unsafe` for zero-allocation parsing:

```go
// Returns a string that is an unsafe view over the underlying bytes
func (v *Value) AsStringUnsafe() (string, error) {
    return unsafeBytesToString(v.Bytes), nil
}
```

## Performance: is it worth it?

Here's a benchmark of string → []byte conversion on a 1KB string, measured on an Apple M4 Pro with Go 1.26.5. The other direction measures the same.

```text
BenchmarkStandardConversion-14       5732211    100.4 ns/op    1024 B/op    1 allocs/op
BenchmarkUnsafeConversion-14      1000000000     0.51 ns/op       0 B/op    0 allocs/op
```

That's about 200x faster, with zero allocations.

But 100ns is nothing if you're doing I/O. Network calls and database queries take milliseconds, so that 100ns is noise.

Use unsafe for:

- HTTP servers handling 100K+ req/s
- Protocol parsers processing GB/s
- Hot loops in data processing pipelines

Don't use unsafe for:

- Normal application code
- Code that does I/O
- Anything where safety matters more than speed

## The dangers

### 1. Memory corruption

```go
s := "hello"
b := unsafe.Slice(unsafe.StringData(s), len(s))
b[0] = 'H'  // May corrupt memory or crash
```

### 2. Race conditions

```go
// Shared byte slice used as string
var shared []byte

go func() {
    s := BytesToString(shared)  // Zero-copy
    fmt.Println(s)
}()

go func() {
    shared[0] = 'X'  // Race! Other goroutine sees corruption
}()
```

### 3. GC hazards

```go
func bad() *int {
    x := 42
    addr := uintptr(unsafe.Pointer(&x))
    // The uintptr doesn't keep x alive, and its stack frame is gone after return
    return (*int)(unsafe.Pointer(addr))  // Dangling pointer
}
```

### 4. Platform dependence

```go
// Assumes 64-bit pointers
type Header struct {
    ptr uintptr  // 8 bytes on 64-bit, 4 bytes on 32-bit
}
```

Your code may break on different architectures.

## Tools for safety

### go vet

Catches common `unsafe` misuses:

```bash
go vet ./...
```

### Race detector

Finds data races involving `unsafe`:

```bash
go test -race ./...
go run -race main.go
```

### [checkptr](https://pkg.go.dev/cmd/compile#hdr-Compiler_Directives)

Runtime checking for `unsafe.Pointer` rules:

```bash
go build -gcflags=all=-d=checkptr ./...
```

Enabled by default with `-race` or `-msan`.

`unsafe` gives you raw memory access and zero-copy conversions at the cost of type safety, memory safety, and portability. Profile first, isolate the unsafe code behind a clean API, and always test with `-race`. For 99% of Go code, you don't need it.

## References

- [unsafe package documentation](https://pkg.go.dev/unsafe)
- [Go 101: Type-Unsafe Pointers](https://go101.org/article/unsafe.html)
- [Safe Use of unsafe.Pointer - Gopher Academy](https://blog.gopheracademy.com/advent-2019/safe-use-of-unsafe-pointer/)
- [Exploring unsafe Features in Go 1.20](https://medium.com/@bradford_hamilton/exploring-unsafe-features-in-go-1-20-a-hands-on-demo-7149ba82e6e1)
- [fasthttp - Zero-allocation HTTP](https://github.com/valyala/fasthttp)
- [unsafe.String and unsafe.StringData](https://boldlygo.tech/archive/2025-01-28-unsafe.string-and-unsafe.stringdata/)
