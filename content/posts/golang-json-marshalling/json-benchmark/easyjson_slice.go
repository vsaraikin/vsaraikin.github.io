package jsonbench

import (
	"github.com/mailru/easyjson/jlexer"
	"github.com/mailru/easyjson/jwriter"
)

// easyjson generates code per struct, not per slice, unless you declare a
// named slice type. These helpers do what the generated slice code would do,
// so easyjson handles the same 100-object payload as every other library.

type easyMarshaler interface {
	MarshalEasyJSON(w *jwriter.Writer)
}

func easyMarshalSlice[T easyMarshaler](items []T) ([]byte, error) {
	w := jwriter.Writer{}
	w.RawByte('[')
	for i := range items {
		if i > 0 {
			w.RawByte(',')
		}
		items[i].MarshalEasyJSON(&w)
	}
	w.RawByte(']')
	return w.BuildBytes()
}

type easyUnmarshaler[T any] interface {
	*T
	UnmarshalEasyJSON(l *jlexer.Lexer)
}

func easyUnmarshalSlice[T any, PT easyUnmarshaler[T]](data []byte, out *[]T) error {
	l := jlexer.Lexer{Data: data}
	l.Delim('[')
	if *out == nil {
		*out = make([]T, 0, 8)
	} else {
		*out = (*out)[:0]
	}
	for !l.IsDelim(']') {
		var v T
		PT(&v).UnmarshalEasyJSON(&l)
		*out = append(*out, v)
		l.WantComma()
	}
	l.Delim(']')
	l.Consumed()
	return l.Error()
}
