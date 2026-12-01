#!/usr/bin/env python3
"""Generate the benchmark charts used in posts as plain SVG files.

Usage: python3 scripts/charts.py            # regenerate every chart
       make charts

No dependencies. Every number below is copied from the post it illustrates,
so if you re-run a benchmark, update the number here and in the post together.
The charts sit next to the Mermaid diagrams in each post's static/ folder.
"""
from pathlib import Path

POSTS = Path(__file__).resolve().parent.parent / "content" / "posts"

# Palette. The site has one (light) theme with a #fbfbfb page background.
TEXT = "#4a4b4f"       # same ink as body text
MUTED = "#85868a"      # secondary labels
GRID = "#e4e4e4"
SURFACE = "#fbfbfb"
BLUE = "#257de0"       # series 1
ORANGE = "#f47230"     # series 2
GRAY = "#b4b5b9"       # baseline / reference rows
FONT = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "SFMono-Regular, Menlo, Consolas, monospace"

W = 680          # viewBox width; posts render images at ~620px
LABEL_W = 150    # left column for row labels
RIGHT_PAD = 120  # room for the value label past the longest bar
BAR_H = 14
ROW_H = 26


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, s, size=12, fill=TEXT, anchor="start", weight=400, font=FONT):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{font}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{esc(s)}</text>')


def bar(x, y, w, h, fill):
    """Horizontal bar: square at the baseline, 4px rounded at the data end."""
    w = max(w, 1.5)
    r = min(4, w / 2, h / 2)
    return (f'<path d="M{x:.1f},{y:.1f} h{w - r:.1f} a{r},{r} 0 0 1 {r},{r} v{h - 2 * r:.1f} '
            f'a{r},{r} 0 0 1 -{r},{r} h-{w - r:.1f} z" fill="{fill}"/>')


def svg(width, height, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" role="img" aria-label="{esc(title)}">\n'
            f'<title>{esc(title)}</title>\n' + "\n".join(body) + "\n</svg>\n")


def write(post, name, content):
    out = POSTS / post / "static" / f"chart-{name}"  # the chart- prefix is what the CSS keys full width on
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content)
    print(f"  {out.relative_to(POSTS.parent.parent)}")


def fmt_num(v):
    if v >= 1000 or v == int(v):
        return f"{v:,.0f}"
    if v >= 100:
        return f"{v:.1f}"
    if v >= 10:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    return f"{v:.2f}".rstrip("0").rstrip(".")


def hbar_panels(title, panels, unit, shared_scale=False, legend=None, footnote=None):
    """Stacked panels of horizontal bars.

    panels: [(panel_title, [(label, value, color, note), ...]), ...]
    note is printed after the value in muted ink (e.g. "311x float64").
    """
    body = []
    y = 8
    if legend:
        x = LABEL_W
        for name, color in legend:
            body.append(f'<rect x="{x}" y="{y}" width="10" height="10" rx="2" fill="{color}"/>')
            body.append(text(x + 16, y + 9, name, 12, MUTED))
            x += 16 + len(name) * 6.8 + 22
        y += 28
    plot_w = W - LABEL_W - RIGHT_PAD
    global_max = max(v for _, rows in panels for _, v, _, _ in rows)
    for ptitle, rows in panels:
        vmax = global_max if shared_scale else max(v for _, v, _, _ in rows)
        if ptitle:
            body.append(text(0, y + 12, ptitle, 13, TEXT, weight=600))
            y += 24
        top = y
        for label, value, color, note in rows:
            cy = y + ROW_H / 2
            body.append(text(LABEL_W - 10, cy + 4, label, 12, TEXT, anchor="end"))
            bw = plot_w * value / vmax
            body.append(bar(LABEL_W, cy - BAR_H / 2, bw, BAR_H, color))
            lx = LABEL_W + max(bw, 1.5) + 8
            val = f"{fmt_num(value)} {unit}"
            body.append(text(lx, cy + 4, val, 12, TEXT, weight=500))
            if note:
                body.append(text(lx + len(val) * 6.9 + 8, cy + 4, note, 11.5, MUTED))
            y += ROW_H
        # baseline
        body.append(f'<line x1="{LABEL_W}" y1="{top + 2}" x2="{LABEL_W}" y2="{y - 2}" stroke="{GRID}" stroke-width="1"/>')
        y += 14
    if footnote:
        body.append(text(0, y + 8, footnote, 11.5, MUTED))
        y += 18
    return svg(W, y, body, title)


# --------------------------------------------------------------------------
# golang-decimals
# --------------------------------------------------------------------------

def decimals():
    post = "golang-decimals"
    data = {
        "Addition": [("float64", 0.27, None), ("govalues", 3.58, "13.4x"), ("cockroach", 16.34, "60.9x"), ("shopspring", 72.30, "269x")],
        "Multiplication": [("float64", 0.27, None), ("govalues", 3.82, "14.2x"), ("cockroach", 13.16, "49.0x"), ("shopspring", 27.25, "101x")],
        "Division": [("float64", 0.28, None), ("cockroach", 77.08, "280x"), ("shopspring", 186.5, "678x"), ("govalues", 197.9, "719x")],
        "(price × qty) + tax − discount": [("float64", 0.51, None), ("govalues", 17.85, "34.8x"), ("cockroach", 79.36, "155x"), ("shopspring", 283.2, "552x")],
    }
    panels = [(name, [(lib, v, GRAY if lib == "float64" else BLUE, note) for lib, v, note in rows])
              for name, rows in data.items()]
    write(post, "decimal-benchmarks.svg", hbar_panels(
        "Decimal library benchmarks in ns/op for addition, multiplication, division and a compound expression",
        panels, "ns", shared_scale=True,
        footnote="ns per operation, lower is better. Gray multipliers are the slowdown against float64. One scale for all four panels."))
    write(post, "decimal-add.svg", decimal_add_diagram())


def box(x, y, w, h, fill="#ffffff", stroke=GRID):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1"/>'


def arrow(x1, y1, x2, y2):
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{MUTED}" stroke-width="1.2" '
            f'marker-end="url(#arr)"/>')


ARROW_DEF = (f'<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
             f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker></defs>')


def decimal_add_diagram():
    """1.20 + 0.005 through shopspring's Add: rescale, add, wrap."""
    b = [ARROW_DEF]
    col = [0, 240, 480]
    bw, bh = 200, 62

    def cell(x, y, head, l1, l2, hot=False):
        out = [box(x, y, bw, bh, "#eef5fd" if hot else "#ffffff", BLUE if hot else GRID)]
        out.append(text(x + 12, y + 18, head, 11, MUTED))
        out.append(text(x + 12, y + 37, l1, 13, TEXT, font=MONO))
        out.append(text(x + 12, y + 54, l2, 13, TEXT, font=MONO))
        return out

    for x, t in zip(col, ["Operands", "1. Rescale to the smaller exp", "2. Add the big.Int values"]):
        b.append(text(x, 14, t, 13, TEXT, weight=600))
    # row 1: 1.20
    b += cell(col[0], 28, "1.20", "value = 120", "exp   = -2")
    b += cell(col[1], 28, "1.20, rescaled (× 10¹)", "value = 1200", "exp   = -3", hot=True)
    b.append(arrow(col[0] + bw + 4, 59, col[1] - 6, 59))
    # row 2: 0.005
    b += cell(col[0], 106, "0.005", "value = 5", "exp   = -3")
    b += cell(col[1], 106, "0.005, unchanged", "value = 5", "exp   = -3")
    b.append(arrow(col[0] + bw + 4, 137, col[1] - 6, 137))
    # result
    b += cell(col[2], 67, "3. New Decimal = 1.205", "value = 1205", "exp   = -3", hot=True)
    b.append(arrow(col[1] + bw + 4, 59, col[2] - 6, 88))
    b.append(arrow(col[1] + bw + 4, 137, col[2] - 6, 108))
    b.append(text(0, 196, "Blue boxes are fresh heap allocations: the rescaled copy and the result each need a new big.Int.", 11.5, MUTED))
    return svg(W, 206, b, "How shopspring/decimal adds 1.20 and 0.005: rescale to a common exponent, add the integers, return a new Decimal")


# --------------------------------------------------------------------------
# cpu-cache
# --------------------------------------------------------------------------

def cpu_cache():
    post = "cpu-cache-what-every-programmer-should-know"
    rows = [("L1 cache", 1, "4 cycles"), ("L2 cache", 4, "12 cycles"),
            ("L3 cache", 12, "40 cycles"), ("RAM", 100, "400 cycles")]
    write(post, "cache-latency.svg", hbar_panels(
        "Access latency by memory level: L1 about 1 ns, L2 about 4 ns, L3 about 12 ns, RAM about 100 ns",
        [(None, [(n, v, BLUE, c) for n, v, c in rows])], "ns",
        footnote="Approximate latency of one access, lower is better."))

    pairs = [
        ("Array sum: sequential vs random index", "ms", "~50x", [("Sequential", 12), ("Random", 620)]),
        ("Matrix traversal: row-major vs column-major", "ms", "7.5x", [("Row-major", 245), ("Column-major", 1842)]),
        ("Iteration: std::vector vs std::list", "ms", "~10x", [("Vector", 8), ("List", 87)]),
        ("Two atomic counters, two goroutines: padded vs sharing a cache line (Apple M4 Pro)", "ms", "4.9x", [("Padded", 1.85), ("False sharing", 9.05)]),
    ]
    # units differ per panel, so build panels by hand to print the right unit
    body, y = [], 8
    plot_w = W - LABEL_W - RIGHT_PAD
    for ptitle, unit, mult, rws in pairs:
        body.append(text(0, y + 12, ptitle, 13, TEXT, weight=600))
        y += 24
        top = y
        vmax = max(v for _, v in rws)
        for i, (label, v) in enumerate(rws):
            cy = y + ROW_H / 2
            body.append(text(LABEL_W - 10, cy + 4, label, 12, TEXT, anchor="end"))
            bw = plot_w * v / vmax
            body.append(bar(LABEL_W, cy - BAR_H / 2, bw, BAR_H, BLUE if i == 0 else ORANGE))
            val = f"{fmt_num(v)} {unit}"
            lx = LABEL_W + max(bw, 1.5) + 8
            body.append(text(lx, cy + 4, val, 12, TEXT, weight=500))
            if i:
                body.append(text(lx + len(val) * 6.9 + 8, cy + 4, mult, 11.5, MUTED))
            y += ROW_H
        body.append(f'<line x1="{LABEL_W}" y1="{top + 2}" x2="{LABEL_W}" y2="{y - 2}" stroke="{GRID}" stroke-width="1"/>')
        y += 14
    body.append(text(0, y + 8, "Same work in both rows of each pair; only the memory layout or access order changes. Each pair has its own scale.", 11.5, MUTED))
    y += 18
    write(post, "access-patterns.svg", svg(W, y, body,
          "Four benchmarks from this post where the cache-friendly version is 5x to 50x faster"))


# --------------------------------------------------------------------------
# lmax-disruptor
# --------------------------------------------------------------------------

def lmax():
    post = "lmax-disruptor"
    rows = [("1 thread, no lock", 300), ("1 thread, CAS", 5700),
            ("1 thread, lock", 10000), ("2 threads, lock", 224000)]
    write(post, "lock-cost.svg", hbar_panels(
        "Time to increment a 64-bit counter 500 million times with different synchronisation",
        [(None, [(n, v, GRAY if i == 0 else BLUE, None if i == 0 else f"{v / 300:,.0f}x")
                 for i, (n, v) in enumerate(rows)])], "ms",
        footnote="Lower is better. Numbers from the LMAX Disruptor technical paper."))

    pats = [("Unicast (1P-1C)", 20.9, 160.4, "7.7x"), ("Pipeline (1P-3C)", 5.2, 101.3, "19.4x"), ("Multicast (1P-3C)", 2.4, 70.0, "29.7x")]
    panels = [(name, [("ArrayBlockingQueue", a, ORANGE, None),
                      ("Disruptor", d, BLUE, sp)]) for name, a, d, sp in pats]
    write(post, "throughput.svg", hbar_panels(
        "Throughput of ArrayBlockingQueue and Disruptor for unicast, pipeline and multicast topologies",
        panels, "M ops/s", shared_scale=True,
        footnote="Millions of operations per second, higher is better. All panels share one scale."))


# --------------------------------------------------------------------------
# atomics
# --------------------------------------------------------------------------

def atomics():
    post = "atomics-go-cpp-deep-dive"
    body, y = [], 8
    plot_w = W - LABEL_W - RIGHT_PAD
    for ptitle, unit, rws in [
        ("Go, one goroutine: one increment", "ns", [("atomic.AddInt64", 1.70), ("sync.Mutex", 1.92)]),
        ("Go, 14 goroutines on one counter: one increment", "ns", [("atomic.AddInt64", 47.51), ("sync.Mutex", 90.79)]),
        ("C++, 4 threads: 100M increments in total", "ms", [("std::atomic", 951), ("std::mutex", 1272)]),
    ]:
        body.append(text(0, y + 12, ptitle, 13, TEXT, weight=600))
        y += 24
        top = y
        vmax = max(v for _, v in rws)
        for i, (label, v) in enumerate(rws):
            cy = y + ROW_H / 2
            body.append(text(LABEL_W - 10, cy + 4, label, 12, TEXT, anchor="end", font=MONO))
            bw = plot_w * v / vmax
            body.append(bar(LABEL_W, cy - BAR_H / 2, bw, BAR_H, BLUE if i == 0 else ORANGE))
            val = f"{fmt_num(v)} {unit}"
            lx = LABEL_W + max(bw, 1.5) + 8
            body.append(text(lx, cy + 4, val, 12, TEXT, weight=500))
            if i:
                body.append(text(lx + len(val) * 6.9 + 8, cy + 4, f"{v / rws[0][1]:.1f}x", 11.5, MUTED))
            y += ROW_H
        body.append(f'<line x1="{LABEL_W}" y1="{top + 2}" x2="{LABEL_W}" y2="{y - 2}" stroke="{GRID}" stroke-width="1"/>')
        y += 14
    body.append(text(0, y + 8, "Lower is better. Each panel has its own scale and unit. Apple M4 Pro.", 11.5, MUTED))
    write(post, "atomic-vs-mutex.svg", svg(W, y + 18, body,
          "Atomic versus mutex increment cost in Go and C++"))


# --------------------------------------------------------------------------
# linux-container-networking
# --------------------------------------------------------------------------

def vxlan():
    """A 1500-byte outer frame budget, split into VXLAN overhead and what is left."""
    post = "linux-container-networking-deep-dive"
    parts = [("Outer Ethernet", 14, "#1b64be"), ("Outer IP", 20, "#257de0"),
             ("UDP", 8, "#519ced"), ("VXLAN", 8, "#84b9f3")]
    b = []
    x0, y0, h = 0, 44, 46
    # The header is 50 bytes and the payload 1450, so true proportions would make
    # the header a 22px sliver. Draw the header at a fixed readable width and say so.
    head_w = 400
    b.append(text(0, 14, "What VXLAN wraps around every pod packet", 13, TEXT, weight=600))
    total = sum(p[1] for p in parts)
    x = x0
    for name, size, color in parts:
        w = head_w * size / total - 2
        b.append(f'<rect x="{x:.1f}" y="{y0}" width="{w:.1f}" height="{h}" rx="3" fill="{color}"/>')
        dark = color in ("#519ced", "#84b9f3")
        b.append(text(x + w / 2, y0 + 20, name, 11.5, "#1a1a1a" if dark else "#ffffff", anchor="middle", weight=500))
        b.append(text(x + w / 2, y0 + 36, f"{size} B", 11.5, "#1a1a1a" if dark else "#ffffff", anchor="middle"))
        x += w + 2
    pw = W - x - 0
    b.append(f'<rect x="{x:.1f}" y="{y0}" width="{pw:.1f}" height="{h}" rx="3" fill="#ffffff" stroke="{GRAY}" stroke-width="1"/>')
    b.append(text(x + pw / 2, y0 + 20, "Original pod frame", 11.5, TEXT, anchor="middle", weight=500))
    b.append(text(x + pw / 2, y0 + 36, "inner IP packet ≤ 1450 B", 11.5, TEXT, anchor="middle"))
    # braces
    yb = y0 + h + 10
    b.append(f'<path d="M{x0},{yb} v6 h{head_w - 2} v-6" fill="none" stroke="{MUTED}" stroke-width="1"/>')
    b.append(text(x0 + head_w / 2, yb + 22, "50 bytes of overhead on every packet", 12, TEXT, anchor="middle", weight=500))
    b.append(f'<path d="M{x},{yb} v6 h{pw} v-6" fill="none" stroke="{MUTED}" stroke-width="1"/>')
    b.append(text(x + pw / 2, yb + 22, "pod MTU = 1500 − 50 = 1450", 12, TEXT, anchor="middle", weight=500))
    b.append(text(0, yb + 48, "Not to scale: at true proportions the four headers together would be 3% of the bar.", 11.5, MUTED))
    write(post, "vxlan-overhead.svg", svg(W, yb + 58, b,
          "VXLAN encapsulation adds 50 bytes: 14 outer Ethernet, 20 outer IP, 8 UDP, 8 VXLAN, leaving a 1450 byte MTU for pods"))


# --------------------------------------------------------------------------
# golang-json-marshalling (numbers filled from json-benchmark/bench.txt)
# --------------------------------------------------------------------------

def parse_bench(path):
    """Read `go test -bench` output into {(Struct, Op, Lib): ns_per_op}."""
    out = {}
    for line in path.read_text().splitlines():
        if not line.startswith("Benchmark"):
            continue
        f = line.split()
        if len(f) < 4 or f[3] != "ns/op":
            continue  # benchmark still running or line interleaved with log output
        name = f[0][len("Benchmark"):].rsplit("-", 1)[0]
        struct, op, lib = name.split("_")
        out[(struct, op, lib)] = float(f[2])
    return out


JSON_LIBS = {"Stdlib": "stdlib", "Sonic": "sonic", "GoJson": "go-json", "Jsoniter": "jsoniter",
             "Segmentio": "segmentio", "EasyJson": "easyjson", "FastJson": "fastjson (parse only)"}


def json_charts():
    post = "golang-json-marshalling"
    bench = POSTS / post / "json-benchmark" / "bench.txt"
    if not bench.exists():
        print("  (skipping JSON charts: run json-benchmark/run.sh first)")
        return
    data = parse_bench(bench)
    sizes = {"Simple": "Simple struct, 100 objects", "Nested": "Nested struct, 100 objects",
             "Complex": "Complex struct, 50 objects"}
    for op, fname, extra in [("Marshal", "json-marshal.svg", []), ("Unmarshal", "json-unmarshal.svg", ["Parse"])]:
        panels = []
        for struct, ptitle in sizes.items():
            rows = [(JSON_LIBS[lib], ns) for (s, o, lib), ns in data.items()
                    if s == struct and (o == op or (o in extra and lib == "FastJson"))]
            rows.sort(key=lambda r: r[1])
            std = dict(rows)["stdlib"]
            panels.append((ptitle, [
                (lib, ns / 1000, GRAY if lib == "stdlib" else BLUE,
                 None if lib == "stdlib" else f"{std / ns:.1f}x stdlib") for lib, ns in rows]))
        write(post, fname, hbar_panels(
            f"JSON {op.lower()} time per library for simple, nested and complex payloads",
            panels, "µs",
            footnote="Microseconds per call, lower is better. Each panel has its own scale. encoding/json in gray."))



# --------------------------------------------------------------------------
# struct byte maps (golang-unsafe, cpu-cache)
# --------------------------------------------------------------------------

PAD = "#e9e9eb"
FIELD_FILLS = [("#257de0", "#ffffff"), ("#84b9f3", "#1a1a1a"), ("#1757ac", "#ffffff")]


def byte_map(title, structs, footnote=None, cell=20):
    """Draw structs as one cell per byte.

    structs: [(name, total_bytes, [(label, offset, size) or ("pad", offset, size)])]
    Rows wrap every 8 bytes worth of cells per line only if wider than the canvas;
    here every struct fits on one line (max 32 bytes * 20px = 640px).
    """
    b, y = [], 6
    colors = {}  # a field keeps its colour in every struct it appears in
    for name, total, fields in structs:
        b.append(text(0, y + 12, name, 13, TEXT, weight=600))
        # narrow fields are labelled above their cell, so leave room under the title
        y += 38 if any(l != "pad" and sz < 3 for l, _, sz in fields) else 22
        for label, off, size in fields:
            x, w = off * cell, size * cell - 2
            if label == "pad":
                b.append(f'<rect x="{x}" y="{y}" width="{w}" height="34" rx="3" fill="{PAD}"/>')
                if size >= 3:
                    b.append(text(x + w / 2, y + 21, f"padding, {size} B", 11, MUTED, anchor="middle"))
            else:
                key = label.split()[-1] if size >= 3 and len(label.split()) == 2 else label.split()[0]
                fill, ink = colors.setdefault(key, FIELD_FILLS[len(colors) % len(FIELD_FILLS)])
                b.append(f'<rect x="{x}" y="{y}" width="{w}" height="34" rx="3" fill="{fill}"/>')
                if size >= 3:
                    b.append(text(x + w / 2, y + 21, label, 11.5, ink, anchor="middle", weight=500, font=MONO))
                else:
                    # too narrow for a label inside: put it above with a tick
                    b.append(text(x + w / 2, y - 4, label.split()[0], 11, TEXT, anchor="middle", font=MONO))
        # offset ruler every 8 bytes
        for off in range(0, total + 1, 8):
            x = min(off * cell, total * cell - 2) if off else 0
            b.append(f'<line x1="{off * cell - (1 if off else 0)}" y1="{y + 38}" x2="{off * cell - (1 if off else 0)}" y2="{y + 44}" stroke="{MUTED}" stroke-width="1"/>')
            b.append(text(off * cell - (1 if off else 0), y + 57, str(off), 11, MUTED,
                          anchor="start" if off == 0 else "middle"))
        y += 78
    if footnote:
        b.append(text(0, y, footnote, 11.5, MUTED))
        y += 10
    return svg(W, y, b, title)


def layouts():
    write("golang-unsafe", "user-layout.svg", byte_map(
        "Memory layout of the User struct on a 64-bit platform: 32 bytes, Age at offset 24, 4 bytes of trailing padding",
        [("User: 32 bytes, alignment 8", 32,
          [("ID int64", 0, 8), ("Name string (pointer + length)", 8, 16), ("Age int32", 24, 4), ("pad", 28, 4)])],
        footnote="One cell per byte, offsets underneath. Offsetof(User{}.Age) is 24 because Name takes two words."))
    write("cpu-cache-what-every-programmer-should-know", "struct-padding.svg", byte_map(
        "BadLayout takes 24 bytes with 14 bytes of padding, GoodLayout takes 16 bytes with 6 bytes of padding",
        [("BadLayout: 24 bytes", 24, [("a", 0, 1), ("pad", 1, 7), ("double b", 8, 8), ("c", 16, 1), ("pad", 17, 7)]),
         ("GoodLayout: 16 bytes", 16, [("double b", 0, 8), ("a", 8, 1), ("c", 9, 1), ("pad", 10, 6)])],
        footnote="One cell per byte. Same three fields in both; gray is padding the compiler inserts for alignment."))


CHARTS = [decimals, cpu_cache, lmax, atomics, vxlan, layouts, json_charts]

if __name__ == "__main__":
    print("Generating charts:")
    for fn in CHARTS:
        fn()
