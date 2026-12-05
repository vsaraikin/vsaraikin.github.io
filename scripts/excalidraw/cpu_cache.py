#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/cpu-cache-what-every-programmer-should-know.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/cpu_cache.py

Needs the sd_diagram generator (Python + headless Chrome renderer). It is not
part of this repo; point SD_DIAGRAM_DIR at the folder that holds sd_diagram.py.
Writes name.excalidraw (editable source) and name.svg next to the post.
"""
import os
import sys

TOOL = os.environ.get("SD_DIAGRAM_DIR", os.path.expanduser(
    "~/Desktop/Projects/assesments/revolut-sys-des/tools/excalidraw"))
sys.path.insert(0, TOOL)
from sd_diagram import Diagram  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                   "content", "posts", "cpu-cache-what-every-programmer-should-know", "static")


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def memory_hierarchy():
    d = Diagram()
    for c in range(2):
        x = c * 330
        l1 = d.box("L1   ~1 ns\n32-64 KB", x, 60, w=220, h=76, fill="green", id=f"l1{c}")
        l2 = d.box("L2   ~4 ns\n256 KB - 1 MB", x, 200, w=220, h=76, fill="yellow", id=f"l2{c}")
        d.group(f"Core {c}", [l1, l2], padding=24)
        d.arrow(l1, l2)
    l3 = d.box("L3   ~12 ns   8-64 MB\nshared by all cores", -24, 380, w=598, h=84, fill="orange", id="l3")
    ram = d.box("RAM   ~100 ns   8-128 GB", -24, 540, w=598, h=84, fill="red", id="ram")
    d.arrow("l20", (110, 380))
    d.arrow("l21", (440, 380))
    d.arrow(l3, ram)
    d.text("each core has\nits own L1 and L2", 620, 140)
    d.text("on a miss, try\nthe next level down", 620, 395)
    d.text("slowest and\nbiggest", 620, 557)
    save(d, "cpu-memory-hierarchy")


def mesi():
    d = Diagram()
    m = d.box("Modified", 100, 100, w=180, h=80, fill="red", id="M")
    e = d.box("Exclusive", 600, 100, w=180, h=80, fill="green", id="E")
    s = d.box("Shared", 100, 500, w=180, h=80, fill="yellow", id="S")
    i = d.box("Invalid", 600, 500, w=180, h=80, fill="gray", id="I")

    # top side
    d.arrow(e, m, "write", color="blue", from_side="left", to_side="right", label_at=(415, 100))
    # left side
    d.arrow(s, m, "write", color="blue", from_side="top", to_side="bottom",
            from_offset=(-40, 0), to_offset=(-40, 0), label_at=(80, 325))
    d.arrow(m, s, "other reads,\nwrite back", color="red", from_side="bottom", to_side="top",
            from_offset=(40, 0), to_offset=(40, 0), label_at=(246, 215))
    # diagonal
    d.arrow(e, s, "other reads", color="red", label_at=(460, 345))
    # right side
    d.arrow(e, i, "other\nwrites", color="red", from_side="bottom", to_side="top",
            from_offset=(-40, 0), to_offset=(-40, 0), label_at=(575, 400))
    d.arrow(i, e, "read, no other\ncore has it", color="blue", from_side="top", to_side="bottom",
            from_offset=(40, 0), to_offset=(40, 0), label_at=(746, 300))
    # bottom side
    d.arrow(i, s, "read, others have it", color="blue", from_side="left", to_side="right",
            from_offset=(0, -20), to_offset=(0, -20), label_at=(345, 480))
    d.arrow(s, i, "other writes", color="red", from_side="right", to_side="left",
            from_offset=(0, 20), to_offset=(0, 20), label_at=(380, 572))
    # outer route Modified -> Invalid
    d.arrow(m, i, "other writes, write back", color="red", from_side="top", to_side="right",
            via=[(190, 30), (950, 30), (950, 540)], label_at=(450, -8))

    d.text("blue: this core reads or writes the line", 100, 640, color="blue")
    d.text("red: another core reads or writes it", 100, 680, color="red")
    save(d, "mesi-state-transitions")


def page_table():
    d = Diagram()
    d.text("virtual address 0x7fff5678", 0, 0)
    vpn = d.box("page number\n0x7fff5", 0, 50, w=240, h=80, fill="yellow", id="vpn")
    off = d.box("offset\n0x678", 250, 50, w=200, h=80, fill="blue", id="off")
    pt = d.box("page table\n0x7fff5 -> frame X", 0, 250, w=240, h=100, id="pt")
    frame = d.box("frame X", 0, 470, w=240, h=80, fill="yellow", id="frame")
    off2 = d.box("offset\n0x678", 250, 470, w=200, h=80, fill="blue", id="off2")
    d.arrow(vpn, pt, "look up", label_at=(135, 178))
    d.arrow(pt, frame)
    d.arrow(off, off2, "copied\nunchanged", label_at=(365, 275))
    d.text("physical address = X × 4096 + 0x678", 0, 575)
    save(d, "page-table-translation")


def multi_level():
    d = Diagram()
    d.text("virtual address", 0, 0)
    d.text("page tables", 400, 0)
    fields = ["9 bits", "9 bits", "9 bits", "9 bits", "12 bits\npage offset"]
    tables = ["PML4", "PDPT", "PD", "PT", "physical page"]
    f, t = [], []
    for k in range(5):
        y = 50 + k * 115
        last = k == 4
        f.append(d.box(fields[k], 0, y, w=180, h=70, fill="blue" if last else "yellow", id=f"f{k}"))
        t.append(d.box(tables[k], 400, y, w=200, h=70, fill="green" if last else None, id=f"t{k}"))
    d.arrow(f[0], t[0], "index", label_at=(262, 52))
    for k in range(1, 4):
        d.arrow(f[k], t[k])
    d.arrow(f[4], t[4], "byte within\nthe page", color="blue", label_at=(235, 555))
    for k in range(4):
        d.arrow(t[k], t[k + 1])
    d.text("each entry\npoints to the\nnext table", 630, 115)
    d.text("the last entry\npoints to\nthe page", 630, 440)
    d.text("4 tables, so 4 memory reads to translate one address", 0, 640)
    save(d, "multi-level-page-table")


def numa():
    d = Diagram()
    mcs = []
    for s in range(2):
        x0 = s * 620
        cores = [d.box(f"core\n{s * 4 + k}", x0 + k * 100, 60, w=90, h=70, id=f"c{s}{k}") for k in range(4)]
        l3 = d.box("L3 cache", x0 + 75, 210, w=240, h=60, id=f"l3{s}")
        mc = d.box("memory\ncontroller", x0 + 75, 340, w=240, h=80, id=f"mc{s}")
        d.group(f"Socket {s}", cores + [l3, mc], padding=26)
        for k, c in enumerate(cores):
            d.arrow(c, (x0 + 120 + k * 50, 210), from_side="bottom")
        d.arrow(l3, mc)
        ram = d.box(f"socket {s} memory", x0 + 75, 580, w=240, h=70, fill="yellow", id=f"ram{s}")
        d.arrow(mc, ram, "local\n~100 ns", both=True, color="green", label_at=(x0 + 212, 482))
        mcs.append(mc)
    d.arrow(mcs[0], mcs[1], "interconnect", both=True, color="red", label_at=(440, 342))
    d.text("other socket's\nmemory:\n~150 ns", 436, 394, color="red")
    save(d, "numa-architecture")


def read_journey():
    d = Diagram()
    start = d.box("CPU has virtual\naddress X", 300, 0, w=200, h=70, id="start")
    tlb = d.box("TLB lookup", 300, 140, w=200, h=64, id="tlb")
    pw = d.box("page walk\n4 levels\n100-1000 cycles", 0, 225, w=210, h=100, fill="red", id="pw")
    ys = [350, 480, 610, 740]
    names = ["L1 cache", "L2 cache", "L3 cache", "RAM"]
    lv = [d.box(n, 300, y, w=200, h=64, id=f"lv{k}") for k, (n, y) in enumerate(zip(names, ys))]
    done = d.box("data\nreturned", 800, 350, w=170, h=454, fill="green", id="done")

    d.arrow(start, tlb)
    d.arrow(tlb, lv[0], "hit\n~1 cycle", color="green", label_at=(415, 250))
    d.arrow(tlb, pw, "miss", color="red", from_side="left", to_side="top", label_at=(170, 150))
    d.arrow(pw, lv[0], color="red", from_side="bottom", to_side="left")
    hits = ["hit  ~4 cycles", "hit  ~12 cycles", "hit  ~40 cycles"]
    for k in range(3):
        y = ys[k] + 32
        d.arrow(lv[k], (800, y), hits[k], color="green", from_side="right", label_at=(570, y - 34))
        d.arrow(lv[k], lv[k + 1], "miss", color="red", label_at=(415, ys[k] + 84))
    y = ys[3] + 32
    d.arrow(lv[3], (800, y), "local node  ~100 ns", from_side="right", label_at=(540, y - 34))
    d.text("remote node  ~150 ns", 540, y + 10)
    save(d, "memory-read-journey")


def prefetcher():
    d = Diagram()
    w, gap = 110, 60
    rows = (
        ("Sequential traversal", ("0", "64", "128", "192", "256"), None,
         "prefetcher sees the pattern and fetches ahead", "~1 ns per access", "green"),
        ("Linked list traversal", ("0", "4096", "128", "8192", "512"), "red",
         "prefetcher can't predict the next address", "~50-100 ns per access", "red"),
    )
    for r, (title, addrs, color, note, cost, cost_color) in enumerate(rows):
        y = r * 260
        d.text(title, 0, y)
        prev = None
        for k, a in enumerate(addrs):
            n = d.box(a, k * (w + gap), y + 45, w=w, h=64, id=f"r{r}a{k}")
            if prev:
                d.arrow(prev, n, color=color)
            prev = n
        d.text(note, 0, y + 135)
        d.text(cost, 0, y + 175, color=cost_color)
    save(d, "prefetcher-patterns")


def row_major():
    d = Diagram()
    fills = ("blue", "yellow", "green")
    c = 70
    d.text("Logical view", 0, 0)
    for r in range(3):
        for k in range(3):
            d.box(str(r * 3 + k), k * c, 45 + r * c, w=c, h=c, fill=fills[r], id=f"g{r}{k}")
        d.text(f"Row {r}", 3 * c + 25, 45 + r * c + 22)
    y = 320
    d.text("Memory layout", 0, y)
    for i in range(9):
        d.box(str(i), i * c, y + 45, w=c, h=c, fill=fills[i // 3], id=f"m{i}")
    for r in range(3):
        d.text(f"Row {r}", r * 3 * c + 1.5 * c, y + 45 + c + 25, anchor="center", align="center")
    save(d, "row-major-layout")


def false_sharing():
    d = Diagram()
    d.text("Cache line (64 bytes)", 0, 0)
    a = d.box("a\n8 bytes", 0, 45, w=130, h=80, fill="blue", id="a")
    b = d.box("b\n8 bytes", 130, 45, w=130, h=80, fill="yellow", id="b")
    d.box("rest of the line\n48 bytes", 260, 45, w=560, h=80, id="rest")
    c1 = d.box("Core 1\nwrites a", -80, 250, w=160, h=80, id="c1")
    c2 = d.box("Core 2\nwrites b", 280, 250, w=160, h=80, id="c2")
    d.arrow(c1, a, color="blue", from_side="top", to_side="bottom")
    d.arrow(c2, b, color="red", from_side="top", to_side="bottom")
    save(d, "false-sharing-line")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    for fn in (memory_hierarchy, mesi, page_table, multi_level, numa, read_journey,
               prefetcher, row_major, false_sharing):
        fn()
