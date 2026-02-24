#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/solana-transactions-explained.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/solana_transactions_explained.py

Needs the sd_diagram generator (Python + headless Chrome renderer). It is not
part of this repo; point SD_DIAGRAM_DIR at the folder that holds sd_diagram.py.
Writes name.excalidraw (editable source) and name.svg next to the post.

Convention: programs (code) are rounded boxes, accounts (data) are circles.
"""
import os
import sys

TOOL = os.environ.get("SD_DIAGRAM_DIR", os.path.expanduser(
    "~/Desktop/Projects/assesments/revolut-sys-des/tools/excalidraw"))
sys.path.insert(0, TOOL)
from sd_diagram import Diagram  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                   "content", "posts", "solana-transactions-explained", "static")


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def eth_vs_solana():
    d = Diagram()
    sc = d.box("Smart contract\ncode + state", 0, 180, w=210, h=120, fill="yellow")
    d.group("Ethereum", [sc], padding=30)
    p = d.box("Program\n(code only)", 360, 180, w=190, h=120, fill="blue")
    a = d.circle("Data account\nAlice's token\nbalance", 690, 0, size=200, fill="yellow")
    b = d.circle("Data account\nBob's token\nbalance", 690, 280, size=200, fill="yellow")
    d.arrow(p, a, "owns", dashed=True)
    d.arrow(p, b, "owns", dashed=True)
    d.group("Solana", [p, a, b], padding=30)
    save(d, "eth-vs-solana")


def account_ownership():
    d = Diagram()
    sp = d.box("System Program", 0, 30, w=220, h=100, fill="blue")
    w = d.circle("Your wallet\n(system\naccount)", 440, 0, size=160, fill="yellow")
    tp = d.box("Token Program", 0, 240, w=220, h=100, fill="blue")
    t = d.circle("Token account\n(your USDC)", 440, 200, size=180, fill="yellow")
    d.arrow(sp, w, "owns")
    d.arrow(tp, t, "owns")
    save(d, "account-ownership")


def program_execution():
    d = Diagram()
    ix = d.box("Transfer instruction\namount: 100 USDC", 0, 290, w=250, h=100)
    tp = d.box("Token Program\n(stateless code)", 0, 560, w=250, h=100, fill="blue")
    d.arrow(ix, tp, "calls")
    src = d.circle("Alice's\ntoken account\n1000 -> 900", 560, 0, size=210, fill="yellow")
    dst = d.circle("Bob's\ntoken account\n500 -> 600", 560, 250, size=210, fill="yellow")
    auth = d.circle("Alice's wallet\n(signer)", 575, 510, size=180)
    d.arrow(ix, src, "1. source\n(writable)", dashed=True, color="gray", label_at=(290, 125))
    d.arrow(ix, dst, "2. destination\n(writable)", dashed=True, color="gray", label_at=(340, 270))
    d.arrow(ix, auth, "3. authority", dashed=True, color="gray", label_at=(420, 400))
    d.arrow(tp, auth, "checks the signature", from_side="right", to_side="left",
            from_offset=(0, 10), to_offset=(0, 30), label_side="below")
    d.text("-100", 808, 92, color="red")
    d.text("+100", 808, 342, color="green")
    d.text("The instruction lists three accounts. The program\nkeeps nothing itself and only edits those accounts.", 0, 740)
    save(d, "program-execution")


def parallel_execution():
    d = Diagram()
    rows = [("Thread 1", "Alice -> Bob (USDC)", "blue"),
            ("Thread 2", "Carol -> Dave (SOL)", "green"),
            ("Thread 3", "Eve -> Frank (BONK)", "orange")]
    for i, (th, tx, fill) in enumerate(rows):
        y = i * 100
        d.text(th, 0, y + 22)
        d.box(tx, 140, y, w=420, h=70, fill=fill, id=f"t{i}")
    d.arrow((140, 310), (640, 310), head="arrow", color="gray")
    d.text("time", 650, 297, color="gray")
    d.text("No account is shared, so Sealevel\nruns all three at the same time.", 140, 345)
    save(d, "parallel-execution")


def pda_vault():
    d = Diagram()
    u = d.box("Alice\n(user)", 0, 120, w=160, h=100)
    sp = d.box("Staking\nProgram", 400, 120, w=190, h=100, fill="blue")
    v = d.circle("Vault (PDA)\n8xK2v9bLqNmV5...\n100 tokens", 600, 400, size=230, fill="yellow")
    d.arrow(u, sp, "1. deposit\n100 tokens", label_side="above")
    d.arrow(sp, v, "2. transfer tokens\nAlice -> vault", from_side="bottom", to_side="top",
            from_offset=(40, 0), label_at=(730, 270))
    d.arrow(v, u, "later: invoke_signed()\nvault -> Alice", dashed=True, color="red",
            from_side="left", to_side="bottom", via=[(80, 515)], label_at=(150, 440))
    d.text("vault address = hash(\"vault\", Alice)\nderived by the program, no private key", 640, 100)
    save(d, "pda-vault")


def token_accounts():
    d = Diagram()
    tp = d.box("Token Program", 250, 0, w=240, h=90, fill="blue")
    m = d.circle("Mint account\n(USDC)\nsupply\ndecimals: 6", 0, 230, size=210, fill="violet")
    a = d.circle("Token account\nAlice's USDC\namount: 1000", 265, 250, size=210, fill="yellow")
    b = d.circle("Token account\nBob's USDC\namount: 500", 530, 230, size=210, fill="yellow")
    d.arrow(tp, m, "owns", label_at=(150, 130))
    d.arrow(tp, a, "owns", label_at=(405, 160))
    d.arrow(tp, b, "owns", label_at=(545, 130))
    d.text("one per token type", 10, 465)
    d.text("one per user, per token type", 330, 485)
    save(d, "token-accounts")


def leader_processing():
    d = Diagram()
    stages = [("Fetch stage", "receive transactions"),
              ("SigVerify stage", "verify signatures,\nremove duplicates"),
              ("Banking stage", "execute in parallel,\nupdate accounts"),
              ("Broadcast stage", "share results with\nother validators")]
    prev = None
    for i, (name, what) in enumerate(stages):
        y = i * 130
        b = d.box(name, 0, y, w=230, h=76, fill="blue" if i == 2 else None, id=f"s{i}")
        d.text(what, 270, y + (25 if "\n" not in what else 13))
        if prev:
            d.arrow(prev, b)
        prev = b
    save(d, "leader-processing")


def tx_lifecycle():
    d = Diagram()
    steps = [("Submit", None, "0 ms", "sent to\nthe leader"),
             ("Processed", "yellow", "~400 ms\n(one slot)", "block can still\nbe skipped"),
             ("Confirmed", "blue", "about one\nslot later", "supermajority of\nstake has voted"),
             ("Finalized", "green", "~12.8 s", "cannot be\nreverted")]
    prev = None
    for i, (name, fill, when, what) in enumerate(steps):
        x = i * 245
        b = d.box(name, x, 130, w=170, h=76, fill=fill, id=f"l{i}")
        d.text(when, x + 85, 75, anchor="center", align="center")
        d.text(what, x + 85, 250, anchor="center", align="center")
        if prev:
            d.arrow(prev, b)
        prev = b
    d.text("TowerBFT timeline", 0, 0)
    save(d, "tx-lifecycle")


def solana_architecture():
    d = Diagram()
    W = 900

    def layer(title, items, y, fill=None, h=80):
        n = len(items)
        gap = 20
        w = (W - gap * (n - 1)) / n
        nodes = [d.box(t, i * (w + gap), y, w=w, h=h, fill=fill, id=f"{title[:3]}{i}") for i, t in enumerate(items)]
        d.group(title, nodes, padding=22)

    layer("TRANSACTIONS (atomic operations)",
          ["signatures", "recent\nblockhash", "instructions", "account list"], 0)
    layer("INSTRUCTIONS (single operations)",
          ["program ID", "account indices", "data"], 230)
    layer("PROGRAMS (code execution)",
          ["stateless", "read and write\naccounts", "can invoke\nother programs"], 460, fill="blue")
    layer("ACCOUNTS (data storage)",
          ["Wallet\n(system)\nholds SOL", "Program\n(executable)\nholds code",
           "Data\n(state)\nholds state", "Mint\n(token)\ntoken config"], 690, fill="yellow", h=110)
    cx = W / 2
    d.arrow((cx, 108), (cx, 172), "bundles one or more", label_at=(cx + 20, 127))
    d.arrow((cx, 338), (cx, 402), "each one calls a program", label_at=(cx + 20, 357))
    d.arrow((cx, 568), (cx, 632), "reads and writes", label_at=(cx + 20, 587))

    steps = ["build", "sign", "submit", "process", "confirm", "finalize"]
    x0, span, w = -22, W + 44, 120
    gap = (span - w * 6) / 5
    for i, s in enumerate(steps):
        x = x0 + i * (w + gap)
        d.box(s, x, 920, w=w, h=56, id=f"lc{i}")
        if i:
            d.arrow((x - gap + 6, 948), (x - 6, 948))
    d.text("Transaction lifecycle", -22, 875)
    save(d, "solana-architecture")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    for f in (eth_vs_solana, account_ownership, program_execution, parallel_execution, pda_vault,
              token_accounts, leader_processing, tx_lifecycle, solana_architecture):
        f()
