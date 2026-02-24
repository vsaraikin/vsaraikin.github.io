#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/linux-perf-profiling-guide.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/linux_perf_profiling_guide.py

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
                   "content", "posts", "linux-perf-profiling-guide", "static")


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def perf_workflow():
    d = Diagram()
    prog = d.box("your program", 330, 0, w=200, h=70, id="prog")

    # counting: perf stat
    cnt = d.box("CPU counters", 0, 200, w=200, h=70, fill="blue", id="cnt")
    d.arrow(prog, cnt, "perf stat", color="blue", label_at=(150, 95))
    d.text("- cycles\n- instructions\n- cache-misses\n- branch-misses", 20, 290)

    # sampling: perf record
    data = d.circle("perf.data", 365, 170, size=130, id="data")
    d.arrow(prog, data, "perf record -g", label_at=(445, 105))
    rep = d.box("interactive\nreport", 730, 195, w=190, h=80, id="rep")
    d.arrow(data, rep, "perf report", label_at=(550, 192))

    raw = d.box("raw trace", 330, 420, w=200, h=64, id="raw")
    fold = d.box("folded stacks", 330, 580, w=200, h=64, id="fold")
    flame = d.box("flame graph SVG", 330, 740, w=200, h=64, fill="yellow", id="flame")
    d.arrow(data, raw, "perf script", label_at=(445, 345))
    d.arrow(raw, fold, "stackcollapse-perf.pl", label_at=(445, 518))
    d.arrow(fold, flame, "flamegraph.pl", label_at=(445, 678))
    save(d, "perf-workflow")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    perf_workflow()
