package decimalbench

import (
	"strconv"
	"testing"

	"github.com/cockroachdb/apd/v3"
	govalues "github.com/govalues/decimal"
	shopspring "github.com/shopspring/decimal"
)

// The float64 inputs are package-level variables and the result goes to a
// package-level sink. With local constants the compiler folds the arithmetic
// away and the benchmark times an empty loop.
var (
	f64Price    = 99.99
	f64Tax      = 8.50
	f64Unit     = 19.99
	f64Quantity = 1000.0
	f64Total    = 12345.67
	f64Count    = 123.0
	f64Item     = 29.99
	f64Qty      = 15.0
	f64Rate     = 0.08
	f64Discount = 5.00
	f64Sink     float64
)

// Benchmark simple addition: price + tax
func BenchmarkAddition_Float64(b *testing.B) {
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		f64Sink = f64Price + f64Tax
	}
}

func BenchmarkAddition_Shopspring(b *testing.B) {
	price := shopspring.NewFromFloat(99.99)
	tax := shopspring.NewFromFloat(8.50)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_ = price.Add(tax)
	}
}

func BenchmarkAddition_Govalues(b *testing.B) {
	price, _ := govalues.Parse("99.99")
	tax, _ := govalues.Parse("8.50")
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _ = price.Add(tax)
	}
}

func BenchmarkAddition_Cockroach(b *testing.B) {
	price, _, _ := apd.NewFromString("99.99")
	tax, _, _ := apd.NewFromString("8.50")
	result := apd.New(0, 0)
	ctx := apd.BaseContext
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _ = ctx.Add(result, price, tax)
	}
}

// Benchmark multiplication: price * quantity
func BenchmarkMultiply_Float64(b *testing.B) {
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		f64Sink = f64Unit * f64Quantity
	}
}

func BenchmarkMultiply_Shopspring(b *testing.B) {
	price := shopspring.NewFromFloat(19.99)
	quantity := shopspring.NewFromInt(1000)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_ = price.Mul(quantity)
	}
}

func BenchmarkMultiply_Govalues(b *testing.B) {
	price, _ := govalues.Parse("19.99")
	quantity, _ := govalues.Parse("1000")
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _ = price.Mul(quantity)
	}
}

func BenchmarkMultiply_Cockroach(b *testing.B) {
	price, _, _ := apd.NewFromString("19.99")
	quantity, _, _ := apd.NewFromString("1000")
	result := apd.New(0, 0)
	ctx := apd.BaseContext
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _ = ctx.Mul(result, price, quantity)
	}
}

// Benchmark division: total / count
func BenchmarkDivide_Float64(b *testing.B) {
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		f64Sink = f64Total / f64Count
	}
}

func BenchmarkDivide_Shopspring(b *testing.B) {
	total := shopspring.NewFromFloat(12345.67)
	count := shopspring.NewFromInt(123)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_ = total.Div(count)
	}
}

func BenchmarkDivide_Govalues(b *testing.B) {
	total, _ := govalues.Parse("12345.67")
	count, _ := govalues.Parse("123")
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _ = total.Quo(count)
	}
}

func BenchmarkDivide_Cockroach(b *testing.B) {
	total, _, _ := apd.NewFromString("12345.67")
	count, _, _ := apd.NewFromString("123")
	result := apd.New(0, 0)
	// BaseContext has Precision 0, and Quo refuses to run with it: it returns
	// an error without dividing. 19 digits matches govalues.
	ctx := apd.BaseContext.WithPrecision(19)
	if _, err := ctx.Quo(result, total, count); err != nil {
		b.Fatal(err)
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _ = ctx.Quo(result, total, count)
	}
}

// Benchmark parsing from string
func BenchmarkParse_Float64(b *testing.B) {
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		f64Sink, _ = strconv.ParseFloat("123.45", 64)
	}
}

func BenchmarkParse_Shopspring(b *testing.B) {
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _ = shopspring.NewFromString("123.45")
	}
}

func BenchmarkParse_Govalues(b *testing.B) {
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _ = govalues.Parse("123.45")
	}
}

func BenchmarkParse_Cockroach(b *testing.B) {
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		_, _, _ = apd.NewFromString("123.45")
	}
}

// Benchmark complex calculation: (price * qty) + tax - discount
func BenchmarkComplex_Float64(b *testing.B) {
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		subtotal := f64Item * f64Qty
		taxAmount := subtotal * f64Rate
		f64Sink = subtotal + taxAmount - f64Discount
	}
}

func BenchmarkComplex_Shopspring(b *testing.B) {
	price := shopspring.NewFromFloat(29.99)
	qty := shopspring.NewFromInt(15)
	tax := shopspring.NewFromFloat(0.08)
	discount := shopspring.NewFromFloat(5.00)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		subtotal := price.Mul(qty)
		taxAmount := subtotal.Mul(tax)
		_ = subtotal.Add(taxAmount).Sub(discount)
	}
}

func BenchmarkComplex_Govalues(b *testing.B) {
	price, _ := govalues.Parse("29.99")
	qty, _ := govalues.Parse("15")
	tax, _ := govalues.Parse("0.08")
	discount, _ := govalues.Parse("5.00")
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		subtotal, _ := price.Mul(qty)
		taxAmount, _ := subtotal.Mul(tax)
		withTax, _ := subtotal.Add(taxAmount)
		_, _ = withTax.Sub(discount)
	}
}

func BenchmarkComplex_Cockroach(b *testing.B) {
	price, _, _ := apd.NewFromString("29.99")
	qty, _, _ := apd.NewFromString("15")
	tax, _, _ := apd.NewFromString("0.08")
	discount, _, _ := apd.NewFromString("5.00")
	ctx := apd.BaseContext
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		subtotal := apd.New(0, 0)
		taxAmount := apd.New(0, 0)
		withTax := apd.New(0, 0)
		result := apd.New(0, 0)
		_, _ = ctx.Mul(subtotal, price, qty)
		_, _ = ctx.Mul(taxAmount, subtotal, tax)
		_, _ = ctx.Add(withTax, subtotal, taxAmount)
		_, _ = ctx.Sub(result, withTax, discount)
	}
}
