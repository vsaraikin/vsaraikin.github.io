#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/asyncio-under-the-hood.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/asyncio_under_the_hood.py [name ...]
"""
import os
import sys

TOOL = os.environ.get("SD_DIAGRAM_DIR", os.path.expanduser(
    "~/Desktop/Projects/assesments/revolut-sys-des/tools/excalidraw"))
sys.path.insert(0, TOOL)
from sd_diagram import Diagram  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                   "content", "posts", "asyncio-under-the-hood", "static")


def save(d, name):
    os.makedirs(OUT, exist_ok=True)
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def layers():
    d = Diagram()
    w = 520
    coro = d.box("your code: async def functions\n(coroutine objects)", 0, 0, w=w, h=80)
    task = d.box("Task: drives one coroutine,\nis itself a Future", 0, 140, w=w, h=80, fill="yellow")
    loop = d.box("event loop\n_ready deque  +  _scheduled heap", 0, 280, w=w, h=80, fill="blue")
    sel = d.box("selector: kqueue (macOS) / epoll (Linux)", 0, 420, w=w, h=70)
    kern = d.box("kernel: sockets, pipes", 0, 550, w=w, h=70, fill="gray")
    d.arrow(task, coro, "coro.send(None)")
    d.arrow(task, loop, "call_soon(__step)", from_offset=(-120, 0), to_offset=(-120, 0))
    d.arrow(loop, sel, "select(timeout)")
    d.arrow(sel, kern)
    pool = d.box("thread pool\ngetaddrinfo, to_thread,\nrun_in_executor", 820, 250, w=260, h=140, fill="orange")
    d.arrow(pool, loop, "call_soon_threadsafe\n+ a byte to the self-pipe", to_side="right", from_side="left",
            label_at=(552, 345))
    d.text("one thread runs everything on the left", 0, 660, color="gray")
    save(d, "asyncio-layers")


def run_once():
    d = Diagram()
    a = d.box("1. pick a timeout\n0 if _ready is not empty,\nelse until the nearest timer", 0, 0, w=330, h=120)
    b = d.box("2. selector.select(timeout)\nthe thread sleeps\nin the kernel here", 470, 0, w=330, h=120, fill="blue")
    c = d.box("3. move to _ready:\ncallbacks of ready sockets\nand timers that are due", 470, 220, w=330, h=120)
    e = d.box("4. run every callback\nthat is in _ready right now", 0, 220, w=330, h=120, fill="yellow")
    d.arrow(a, b)
    d.arrow(b, c)
    d.arrow(c, e)
    d.arrow(e, a, "next iteration")
    d.text("callbacks added during step 4 wait for the next turn,\n"
           "so a busy task cannot starve socket polling", 0, 380, color="gray")
    save(d, "run-once")


def task_step():
    d = Diagram()
    x = 0
    t = d.box("Task.__step()", x, 0, w=240, h=64, fill="yellow")
    m = d.box("main()", x, 120, w=240, h=64)
    f = d.box("fetch()", x, 240, w=240, h=64)
    s = d.box("asyncio.sleep(1)", x, 360, w=240, h=64)
    fu = d.box("Future.__await__\nyield self", x, 480, w=240, h=80, fill="blue")
    for a, b in [(t, m), (m, f), (f, s), (s, fu)]:
        d.arrow(a, b, from_offset=(-50, 0), to_offset=(-50, 0), color="green")
    d.text("send(None) goes down\nthrough every await", -250, 250, color="green")
    d.arrow(fu, t, "the Future comes back up\nas the value of send()",
            from_side="right", to_side="right", via=[(330, 520), (330, 32)], color="blue")
    d.text("Task then calls\nfuture.add_done_callback(self.__wakeup)\nand returns to the loop", 380, 0)
    d.text("the whole chain stays frozen\nuntil the Future gets a result", 380, 400, color="gray")
    save(d, "task-step")


def sleep_timeline():
    d = Diagram()
    steps = [
        ("sleep(1) creates a Future\nand calls call_later(1, ...)", None),
        ("Future is yielded up;\nTask registers __wakeup", None),
        ("loop: select(timeout=1.0)\nthread sleeps in the kernel", "blue"),
        ("timer is due: set_result(None)\ncall_soon(task.__wakeup)", None),
        ("__wakeup -> __step\ncoro.send(None)", "yellow"),
        ("sleep() returns,\nfetch() continues", "green"),
    ]
    nodes = []
    for i, (label, fill) in enumerate(steps):
        col, row = i % 3, i // 3
        nodes.append(d.box(label, col * 380, row * 200, w=320, h=110, fill=fill))
    for a, b in zip(nodes, nodes[1:]):
        if b is nodes[3]:
            d.arrow(a, b, via=[(800, 150), (160, 150)], to_side="top")
        else:
            d.arrow(a, b)
    d.text("t = 0", 0, -40, color="gray")
    d.text("t = 1 s", 230, 165, color="gray")
    save(d, "sleep-timeline")


ALL = [layers, run_once, task_step, sleep_timeline]

if __name__ == "__main__":
    wanted = set(sys.argv[1:])
    for fn in ALL:
        if not wanted or fn.__name__ in wanted:
            fn()
