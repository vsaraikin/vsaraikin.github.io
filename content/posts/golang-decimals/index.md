---
title: "How Do Go Decimal Packages Work Under the Hood?"
date: 2025-11-19
lastmod: 2026-12-01
draft: false
description: "Inside shopspring/decimal: what type Decimal hides, why .Add allocates 6 times, and how three libraries trade precision for speed."
tags: ["go", "performance"]
---

## The 0.1 + 0.2 problem

Try this in any language:

```go
fmt.Println(0.1 + 0.2) // 0.30000000000000004
```

That's IEEE 754 doing what it was designed to do.

Computers store numbers in binary (powers of 2), and most decimal fractions can't be represented exactly that way. The closest float64 can get to 0.1 is:

```text
0.1000000000000000055511151231257827021181583404541015625
```

If you're calculating the distance to the nearest cafe in Google Maps, who cares. For money, this kills you.

## Decimal libraries

Decimal libraries solve the problem by storing numbers in base 10, which gets rid of the rounding errors.

Go has three options, and all of them are slower than float64.

| Library                                                         | Performance | Precision | Memory                      | Notes                    |
| --------------------------------------------------------------- | ----------- | --------- | --------------------------- | ------------------------ |
| **[shopspring/decimal](https://github.com/shopspring/decimal)** | Slowest     | Unlimited | Allocates heavily           | Most popular, safest API |
| **[cockroachdb/apd](https://github.com/cockroachdb/apd)**       | Middle      | Unlimited | Mutable, reuses memory      | Used in CockroachDB SQL  |
| **[govalues/decimal](https://github.com/govalues/decimal)**     | Fastest     | 19 digits | Stack-allocated, zero alloc | Returns an error on overflow |

## Benchmarks

Test environment: Apple M4 Pro, Go 1.25.1. The benchmark code is in `decimal-benchmark` next to this post.

### Addition

```text
Library      ns/op    B/op    allocs   vs float64
float64      0.27     0       0        1.0x
govalues     3.58     0       0        13.4x
cockroach    16.34    0       0        60.9x
shopspring   72.30    176     6        269x
```

### Multiplication

```text
Library      ns/op    B/op    allocs   vs float64
float64      0.27     0       0        1.0x
govalues     3.82     0       0        14.2x
cockroach    13.16    0       0        49.0x
shopspring   27.25    80      2        101x
```

### Division

```text
Library      ns/op    B/op    allocs   vs float64
float64      0.28     0       0        1.0x
cockroach    77.08    0       0        280x
shopspring   186.5    368     12       678x
govalues     197.9    0       0        719x
```

Division kills govalues. `12345.67 / 123` has no exact 19-digit answer, so the fast uint64 path gives up and the library redoes the division with a `big.Int` taken from a `sync.Pool`.

cockroachdb/apd needs an explicit precision to divide. Its `BaseContext` has precision 0, and `Quo` returns an error with it, so the benchmark uses 19 digits to match govalues.

### Complex ((price × qty) + tax - discount)

```text
Library      ns/op    B/op    allocs   vs float64
float64      0.51     0       0        1.0x
govalues     17.85    0       0        34.8x
cockroach    79.36    0       0        155x
shopspring   283.2    616     19       552x
```

Here are all four benchmarks on one scale.

![Decimal library benchmarks: ns per operation for addition, multiplication, division and a compound expression](static/chart-decimal-benchmarks.svg)
*ns per operation, Apple M4 Pro, Go 1.25.1. The float64 bars are there, they're just too short to see.*

Notice that the ranking isn't stable. govalues is the fastest decimal in three panels and the slowest in division.

## What's inside `type Decimal struct`

The most popular library, shopspring/decimal, stores every number as two fields:

```go
type Decimal struct {
    value *big.Int
    exp   int32
}
```

The number is `value × 10^exp`. So `12.345` is stored as `value=12345, exp=-3`. The value field is a pointer to `math/big.Int`, a variable-length integer that lives on the heap.

That pointer is where the unlimited precision comes from. It's also where the performance cost comes from, because every number involves a heap allocation.

## How `.Add` works

```go
func (d Decimal) Add(d2 Decimal) Decimal {
    rd, rd2 := RescalePair(d, d2)
    d3Value := new(big.Int).Add(rd.value, rd2.value)
    return Decimal{
        value: d3Value,
        exp:   rd.exp,
    }
}
```

It takes three steps.

First, rescale to a common exponent. You can't add `120 × 10⁻²` and `5 × 10⁻³` directly because the exponents differ. `RescalePair` picks the smaller exponent (more precise) and scales the other operand up:

```go
func RescalePair(d1 Decimal, d2 Decimal) (Decimal, Decimal) {
    if d1.exp < d2.exp {
        return d1, d2.rescale(d1.exp)
    } else if d1.exp > d2.exp {
        return d1.rescale(d2.exp), d2
    }
    return d1, d2
}
```

`rescale` computes `10^diff` and multiplies the value. To rescale `1.20` (value=120, exp=-2) to exp=-3: compute `10^1 = 10`, multiply `120 × 10 = 1200`. Now both operands have exp=-3.

Second, add the big.Int values. `new(big.Int).Add(1200, 5)` = 1205. This allocates a fresh `big.Int` on the heap.

Third, return a new Decimal. `Decimal{value: 1205, exp: -3}` = 1.205.

![How shopspring/decimal adds 1.20 and 0.005: rescale to a common exponent, add the integers, return a new Decimal](static/chart-decimal-add.svg)
*`1.20 + 0.005` step by step.*

## Why 6 allocations for a single Add

The benchmark says `shopspring 72.30 ns/op, 176 B/op, 6 allocs`. Where do the 6 allocations come from?

A new `big.Int` costs two heap allocations: one for the struct and one for the slice that holds its digits. The benchmark adds `99.99` (exp=-2) and `8.5` (exp=-1), so one operand has to be rescaled. `rescale` creates two `big.Int` values: a copy of the original value and the power of 10. The multiplication then writes into the copy. That's four allocations. The `new(big.Int)` for the sum adds two more, which makes six.

When the exponents already match, `rescale` is skipped and `Add` allocates twice. `testing.AllocsPerRun` confirms both numbers.

This is a deliberate design choice. shopspring chose immutability: every method returns a new Decimal and never mutates the receiver. That makes the API safe and leaves a lot of garbage for the GC.

## The other two approaches

cockroachdb/apd is mutable (like `math/big`):

```go
result := apd.New(0, 0)
ctx.Add(result, a, b) // Reuses result
ctx.Mul(result, result, c) // Still reusing
```

The coefficient is still a big integer, but `ctx.Add(z, x, y)` writes into `z` instead of allocating. Since v3 the coefficient is apd's own `BigInt`, which keeps small values in an inline array and only falls back to a heap `big.Int` for large ones. That's faster but more error-prone, since you can accidentally mutate inputs.

govalues/decimal keeps `big.Int` off the common path. The whole decimal fits in 16 bytes (a sign, a scale and a uint64 coefficient), so it's stack-allocated with zero heap allocations. The tradeoff is 19 digits of precision. Results that need more are rounded, and if the integer part doesn't fit in 19 digits the method returns an error.

You pay a 13-719x performance penalty for correctness. Where you land in that range depends on which tradeoff you pick: unlimited precision with heap pressure, mutable reuse with footguns, or fixed precision with overflow risk.
