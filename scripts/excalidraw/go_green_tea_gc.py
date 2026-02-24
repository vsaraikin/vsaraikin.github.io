#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/go-green-tea-gc.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/go_green_tea_gc.py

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
                   "content", "posts", "go-green-tea-gc", "static")


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def page_strip(d, name, y, marked, cells=16, x0=220, size=44):
    """One span drawn as a row of same-sized object slots; marked ones are green."""
    d.text(f"{name}: {len(marked)} marked objects", x0, y - 36)
    for i in range(cells):
        d.box("", x0 + i * size, y, w=size, h=size, fill="green" if i in marked else None,
              id=f"{name}-{i}")
    x1 = x0 + cells * size
    d.arrow((x0, y + size + 22), (x1, y + size + 22), color="green")
    d.text(f"all {len(marked)} scanned in one sequential sweep", x0, y + size + 32, color="green")
    return (x0 - 8, y + size / 2)


def old_vs_new():
    d = Diagram()
    # old collector: one object at a time, each on a different page
    d.text("Old GC: the work list holds objects", 0, 0, size=24)
    stack = d.box("work stack\n(LIFO)", 0, 60, w=140, h=76)
    objs = [d.box(f"Object {n}\npage {p}", 200 + i * 180, 60, w=135, h=76, fill="red", id=f"o{i}")
            for i, (n, p) in enumerate([("A", 7), ("B", 231), ("C", 42), ("D", 890), ("E", 3)])]
    d.arrow(stack, objs[0])
    for a, b in zip(objs, objs[1:]):
        d.arrow(a, b, color="red")
    d.text("every red arrow is a jump to another page, likely a cache miss", 200, 158, color="red")

    # Green Tea: one page at a time, its marked objects side by side
    y0 = 270
    d.text("Green Tea: the work list holds pages", 0, y0, size=24)
    queue = d.box("work queue\n(FIFO)", 0, y0 + 155, w=140, h=76)
    p7 = page_strip(d, "page 7", y0 + 100, {1, 2, 6, 9, 13})
    p42 = page_strip(d, "page 42", y0 + 280, {0, 1, 3, 4, 5, 7, 8, 10, 11, 12, 14, 15})
    d.arrow(queue, p7, from_side="right", from_offset=(0, -18))
    d.arrow(queue, p42, from_side="right", from_offset=(0, 18))
    save(d, "old-gc-vs-green-tea")


def algorithm():
    d = Diagram()
    steps = [
        ("1. worker dequeues a span\n(page 42, 8 gray objects)", "blue"),
        ("2. gray but not black\n= the 8 objects to scan", "yellow"),
        ("3. copy gray bits to black:\nall 8 now count as scanned", "yellow"),
        ("4. scan each of those objects\nand follow its pointers", None),
        ("5. pointer into page 77:\nset the gray bit of the target", None),
        ("6. enqueue page 77\nif it is not queued yet", "blue"),
    ]
    boxes = [d.box(t, 400, i * 140, w=480, h=90, fill=f, id=f"s{i}") for i, (t, f) in enumerate(steps)]
    for a, b in zip(boxes, boxes[1:]):
        d.arrow(a, b, from_side="bottom", to_side="top")
    queue = d.box("page queue\n(FIFO)", 0, 350, w=200, h=90, fill="blue")
    d.arrow(queue, boxes[0], from_side="top", to_side="left", via=[(100, 45)])
    d.arrow(boxes[5], queue, from_side="left", to_side="bottom", via=[(100, 745)])
    d.text("while a page waits,\nmore of its objects\nget marked gray", 125, 520)
    d.text("span = 8 KiB page of\nsame-sized objects", 125, 130)
    save(d, "green-tea-algorithm")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    for f in (old_vs_new, algorithm):
        f()
