#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/distributed-systems-main-ideas.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/distributed_systems.py

Needs the sd_diagram generator (Python + headless Chrome renderer). It is not
part of this repo; point SD_DIAGRAM_DIR at the folder that holds sd_diagram.py.
Writes name.excalidraw (editable source) and name.svg next to the post.
"""
import math
import os
import sys

TOOL = os.environ.get("SD_DIAGRAM_DIR", os.path.expanduser(
    "~/Desktop/Projects/assesments/revolut-sys-des/tools/excalidraw"))
sys.path.insert(0, TOOL)
from sd_diagram import Diagram  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                   "content", "posts", "distributed-systems-main-ideas", "static")


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def gossip():
    d = Diagram()
    pos = {0: (0, 200), 2: (230, 60), 4: (230, 200), 1: (230, 340),
           5: (460, 30), 6: (460, 250), 3: (460, 410), 7: (690, 410)}
    n = {i: d.circle(f"n{i}", x, y, size=90, fill="yellow" if i == 0 else None) for i, (x, y) in pos.items()}
    for a, b, r in [(0, 1, 1), (0, 2, 2), (1, 3, 2), (0, 4, 3), (2, 5, 3), (1, 6, 3), (3, 7, 3)]:
        d.arrow(n[a], n[b], str(r), color={1: "red", 2: "blue", 3: "green"}[r])
    d.text("the number on an arrow is the round\nin which that node heard the news", 0, 540)
    d.text("after round 1: 2 know     round 2: 4     round 3: 8", 0, 620)
    save(d, "gossip-rounds")


def quorum():
    d = Diagram()
    r = [d.circle(f"R{i + 1}", 60 + i * 170, 90, size=100, fill="yellow" if i == 2 else None) for i in range(5)]
    d.group(None, r[:3], padding=28, color="blue")
    d.group(None, r[2:], padding=48, color="red")
    d.text("write goes to W = 3", 40, 0, color="blue")
    d.text("read asks R = 3", 640, 0, color="red")
    d.text("N = 5.  W + R = 6 > 5, so every read set shares\nat least one replica with every write set. Here it is R3.", 60, 290)
    save(d, "quorum-overlap")


def stale_read():
    d = Diagram()
    panels = [
        ("1. write(1) is still in flight", {"R1": "0", "R2": "0", "R3": "1"}, []),
        ("2. first read asks R1 and R3", {"R1": "0", "R2": "0", "R3": "1"}, ["R1", "R3"]),
        ("3. second read asks R1 and R2", {"R1": "0", "R2": "0", "R3": "1"}, ["R1", "R2"]),
    ]
    results = ["only R3 has the new value", "newest answer wins: returns 1", "nobody has it: returns 0"]
    for p, (title, vals, asked) in enumerate(panels):
        y0 = p * 190
        nodes = []
        for i, (name, v) in enumerate(vals.items()):
            fill = "blue" if name in asked else None
            nodes.append(d.box(f"{name} = {v}", i * 135, y0 + 60, w=120, h=70, fill=fill, id=f"p{p}{name}"))
        d.group(title, nodes, padding=22)
        d.text(results[p], 460, y0 + 82, color="red" if p == 2 else None)
    d.text("blue = the replicas this read asked", 0, 580)
    save(d, "stale-read")


def sequence(d, lanes, x_end, lane_x=0, lane_w=150):
    """Draw lane headers with horizontal lifelines. Returns {name: y}."""
    ys = {}
    for i, name in enumerate(lanes):
        y = i * 110
        b = d.box(name, lane_x, y, w=lane_w, h=60, id=f"lane{i}")
        ys[name] = y + 30
        d.arrow((lane_x + lane_w + 10, y + 30), (x_end, y + 30), head="", color="gray", width=1)
    return ys


def fan(d, ys, src, dsts, x, label, color=None, back=False, dx=70, label_dy=-62):
    for t in dsts:
        a, b = (x, ys[src]), (x + dx, ys[t])
        if back:
            a, b = (x, ys[t]), (x + dx, ys[src])
        d.arrow(a, b, color=color)
    top = min(ys[src], *(ys[t] for t in dsts))
    d.text(label, x - 20, top + label_dy, color=color)


def paxos():
    d = Diagram()
    acc = ["Acceptor 1", "Acceptor 2", "Acceptor 3"]
    ys = sequence(d, ["Proposer"] + acc, 1010, lane_w=170)
    fan(d, ys, "Proposer", acc, 240, "prepare(5)", "blue")
    fan(d, ys, "Proposer", acc, 420, "promise(5)", "blue", back=True)
    fan(d, ys, "Proposer", acc, 630, "accept(5, v)", "green")
    fan(d, ys, "Proposer", acc, 820, "accepted", "green", back=True)
    d.text("phase 1: reserve the number", 230, 420, color="blue")
    d.text("phase 2: store the value", 620, 420, color="green")
    d.text("v is chosen once a majority\nhas accepted (5, v)", 620, 465)
    save(d, "paxos-phases")


def two_phase_commit():
    d = Diagram()
    shards = ["Shard A", "Shard B"]
    ys = sequence(d, ["Coordinator"] + shards, 1010, lane_w=170)
    fan(d, ys, "Coordinator", shards, 240, "prepare", "blue")
    fan(d, ys, "Coordinator", shards, 430, "prepared", "blue", back=True)
    fan(d, ys, "Coordinator", shards, 640, "commit", "green")
    fan(d, ys, "Coordinator", shards, 830, "done", "green", back=True)
    d.text("each shard takes its locks and\nwrites the changes to its log", 230, 310, color="blue")
    d.text("decision is logged first,\nthen locks are released", 630, 310, color="green")
    save(d, "two-phase-commit")


def replicated_log():
    d = Diagram()
    for i, t in enumerate(["CAS(x, y1)", "CAS(x, y2)", "CAS(x, y3)"]):
        c = d.box(t, 0, i * 110, w=160, h=64, id=f"c{i}")
    tob = d.service("total order\nbroadcast", 270, 85, w=190, h=140)
    for i in range(3):
        d.arrow(f"c{i}", tob)
    log = [d.box(t, 560 + i * 170, 120, w=160, h=70, fill="yellow", id=f"l{i}")
           for i, t in enumerate(["1: CAS(x, y2)", "2: CAS(x, y3)", "3: CAS(x, y1)"])]
    d.group("one log, same on every replica", log, padding=22)
    d.arrow(tob, log[0])
    reps = [d.service(f"replica {i + 1}\nvalue = y2", 560 + i * 185, 330, w=165, h=90, id=f"r{i}") for i in range(3)]
    for r in reps:
        d.arrow(log[1], r, from_side="bottom", from_offset=(0, 24))
    d.text("three clients race", 0, 330)
    d.text("only the first CAS in the log succeeds,\nand it is the same one everywhere", 0, 380)
    save(d, "replicated-log")


def ring():
    d = Diagram()
    cx, cy, R = 330, 300, 230
    d.circle("", cx - R, cy - R, size=2 * R, id="ring")

    def at(deg, r=R):
        a = math.radians(deg - 90)
        return cx + r * math.cos(a), cy + r * math.sin(a)

    servers = {"A": 20, "B": 110, "C": 200, "D": 290}
    nodes = {}
    for name, deg in servers.items():
        x, y = at(deg)
        nodes[name] = d.circle(name, x - 38, y - 38, size=76, fill="blue")
    kx, ky = at(65)
    k = d.box("key k", kx - 45, ky - 24, w=90, h=48, fill="yellow")
    d.arrow(k, nodes["B"], "stored on the next\nserver clockwise", color="red", label_at=(610, 265))
    d.text("hash space\n0 .. 2^64, joined\ninto a ring", cx - 80, cy - 45)
    d.text("B owns the arc from A to B.\nAdd a server between A and B\nand only that arc is split.", 640, 380)
    save(d, "hash-ring")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    for f in (gossip, quorum, stale_read, replicated_log, paxos, ring, two_phase_commit):
        f()
