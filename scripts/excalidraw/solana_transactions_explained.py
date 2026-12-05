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


def account_fields():
    d = Diagram()
    rows = [("address", "32 bytes", "public key, like a file path"),
            ("lamports", "u64", "SOL balance"),
            ("data", "[u8]", "arbitrary bytes"),
            ("owner", "Pubkey", "program that controls it"),
            ("executable", "bool", "is this code?"),
            ("rent_epoch", "u64", "deprecated")]
    nodes = []
    for i, (name, typ, what) in enumerate(rows):
        y = i * 80 + (30 if i else 0)
        nodes.append(d.box(name, 0, y, w=180, h=60, fill="yellow" if i == 0 else None,
                           min_pad=(20, 14), id=f"f{i}"))
        d.text(typ, 245, y + 17)
        d.text(what, 375, y + 17, color="gray")
    d.group("Account", nodes, padding=24)
    save(d, "account-fields")


def token_account_layout():
    d = Diagram()
    cells = [("mint", "32 bytes", 160, None), ("owner", "32 bytes", 160, None),
             ("amount", "8 bytes", 130, "yellow"), ("delegate", "36 bytes", 160, None),
             ("state", "1 byte", 100, None), ("3 more\nfields", "56 bytes", 150, "gray")]
    x = 0
    for i, (name, size, w, fill) in enumerate(cells):
        d.box(name, x, 0, w=w, h=80, fill=fill, min_pad=(16, 14), id=f"c{i}")
        d.text(size, x + w / 2, 115, anchor="center", align="center")
        x += w
    d.arrow((0, 160), (x, 160), head="", color="gray", width=1)
    d.text("165 bytes of account data", x / 2, 190, anchor="center", align="center", color="gray")
    save(d, "token-account-layout")


def instruction_transfer_sol():
    d = Diagram()
    fields = [("program_id", "which program to call", 0),
              ("accounts", "list of accounts to pass", 170),
              ("data", "bytes telling the\nprogram what to do", 370)]
    f = {}
    for name, what, y in fields:
        f[name] = d.box(name, 0, y, w=180, h=60, min_pad=(20, 14), id=name)
        d.text(what, 0, y + 72, color="gray")
    sp = d.box("System Program\n(1111...1111)", 330, -12, w=280, h=84, fill="blue")
    a = d.box("Alice\nis_signer: true\nis_writable: true", 330, 140, w=220, h=120, fill="yellow")
    b = d.box("Bob\nis_signer: false\nis_writable: true", 580, 140, w=220, h=120, fill="yellow")
    t = d.box("2, 0, 0, 0", 330, 370, w=160, h=60, min_pad=(20, 14))
    amt = d.box("64, 66, 15, 0, 0, 0, 0, 0", 510, 370, w=290, h=60, min_pad=(20, 14))
    d.text("instruction type\n(transfer)", 410, 480, anchor="center", align="center", color="gray")
    d.text("1M lamports", 655, 468, anchor="center", align="center", color="gray")
    d.arrow(f["program_id"], sp, from_side="right", to_side="left")
    d.arrow(f["accounts"], a, from_side="right", to_side="left")
    d.arrow(f["data"], t, from_side="right", to_side="left")
    d.text("Example: transfer SOL from Alice to Bob", 0, -80)
    save(d, "instruction-transfer-sol")


def tx_structure():
    d = Diagram()
    d.box("signatures: [sig1, sig2, ...]\n64 bytes each", 0, 0, w=440, h=84, fill="yellow")
    hdr = d.box("header\nnum_required_signatures: 2\nnum_readonly_signed: 0\nnum_readonly_unsigned: 2",
                0, 180, w=440, h=140)
    keys = [("Alice", "signer, writable"), ("Bob", "signer, writable"),
            ("Token Account A", "writable"), ("Token Account B", "writable"),
            ("Token Program", "read-only"), ("System Program", "read-only")]
    d.text("account_keys", 0, 352)
    kn = []
    for i, (k, flag) in enumerate(keys):
        fill = "blue" if i >= 4 else None
        kn.append(d.box(f"{i}  {k}, {flag}", 0, 392 + i * 64, w=440, h=54, fill=fill,
                        min_pad=(20, 12), id=f"k{i}"))
    bh = d.box("recent_blockhash\n\"5eykt4UsFv8P8NJdTR...\"", 0, 792, w=440, h=84)
    d.text("instructions", 560, 352)
    i1 = d.box("program_id_index: 4\naccount_indices: [2, 3, 0]\ndata: [3, ...]",
               560, 392, w=330, h=120, id="i1")
    d.text("Transfer tokens", 560, 522, color="gray")
    i2 = d.box("program_id_index: 5\naccount_indices: [0, 1]\ndata: [2, ...]",
               560, 600, w=330, h=120, id="i2")
    d.text("Transfer SOL", 560, 730, color="gray")
    d.arrow(i1, kn[4], from_side="left", to_side="right", color="blue")
    d.arrow(i2, kn[5], from_side="left", to_side="right", color="blue")
    d.group("message", [hdr, bh, i1, i2] + kn, padding=26)
    save(d, "tx-structure")


def pda_bump():
    d = Diagram()
    tries = [("255", "on curve: has a private key, bad", "red", None),
             ("254", "on curve: has a private key, bad", "red", None),
             ("253", "off curve: no private key, good", "green", "green")]
    prev = None
    for i, (bump, res, color, fill) in enumerate(tries):
        y = i * 140
        b = d.box(f"hash(seeds, program_id, {bump})", 0, y, w=380, h=70, fill=fill,
                  min_pad=(24, 14), id=f"b{i}")
        d.text(res, 420, y + 22, color=color)
        if prev:
            d.arrow(prev, b, "try the next bump", label_at=(205, y - 52), color="gray")
        prev = b
    d.text("The first bump that produces an off-curve\naddress is the canonical bump.", 0, 380)
    save(d, "pda-bump")


def pda_runtime_check():
    d = Diagram()
    p = d.box("MyProgram (Abc123...)\nwants to modify 8xK2v9bLqNmV5... (PDA)", 110, 0, w=500, h=90, fill="blue")
    c = d.box("hash([\"vault\", Alice], Abc123..., 253)\n= 8xK2v9b... ?", 110, 190, w=500, h=90)
    ok = d.box("program can modify\nthis account", 0, 400, w=280, h=90, fill="green")
    no = d.box("access denied", 440, 400, w=280, h=90, fill="red")
    d.arrow(p, c, "runtime check", label_at=(380, 122))
    d.arrow(c, ok, "YES", color="green", from_side="bottom", to_side="top",
            from_offset=(-110, 0), label_at=(85, 320))
    d.arrow(c, no, "NO", color="red", from_side="bottom", to_side="top",
            from_offset=(110, 0), label_at=(600, 320))
    save(d, "pda-runtime-check")


def ata_derivation():
    d = Diagram()
    w = d.box("wallet_address\nAlice (7EcDh...)", 0, 0, w=280, h=90, fill="yellow")
    m = d.box("mint_address\nUSDC (EPjFW...)", 310, 0, w=280, h=90, fill="violet")
    a = d.box("ata_program\nATokenGPvbdGVxr...", 620, 0, w=280, h=90, fill="blue")
    f = d.box("find_program_address(\n[Alice, Token Program, USDC],\nATA Program\n)",
              210, 200, w=480, h=150)
    o = d.box("Alice's USDC ATA\n9WzDX...", 290, 460, w=320, h=90, fill="yellow")
    d.arrow(w, f, from_side="bottom", to_side="top", to_offset=(-120, 0))
    d.arrow(m, f, from_side="bottom", to_side="top")
    d.arrow(a, f, from_side="bottom", to_side="top", to_offset=(120, 0))
    d.arrow(f, o, "same inputs, same address", label_at=(470, 385))
    save(d, "ata-derivation")


def raw_tx_bytes():
    d = Diagram()
    sections = [
        ("signatures", "yellow", [
            ([("01", 70)], "1 signature"),
            ([("64 bytes: Alice's sig", 300)], None)]),
        ("header", "gray", [
            ([("01", 70)], "1 signer required"),
            ([("00", 70)], "0 read-only signers"),
            ([("01", 70)], "1 read-only non-signer")]),
        ("account keys", "blue", [
            ([("04", 70)], "4 accounts"),
            ([("32 bytes: Alice wallet", 300)], "index 0, signer, writable"),
            ([("32 bytes: Alice ATA", 300)], "index 1, writable"),
            ([("32 bytes: Bob ATA", 300)], "index 2, writable"),
            ([("32 bytes: Token Program", 300)], "index 3, read-only")]),
        ("blockhash", "violet", [
            ([("32 bytes: recent blockhash", 300)], None)]),
        ("instructions", "green", [
            ([("01", 70)], "1 instruction"),
            ([("03", 70)], "program index (Token Program)"),
            ([("03", 70)], "3 accounts in instruction"),
            ([("01 02 00", 130)], "account indices"),
            ([("09", 70)], "data length"),
            ([("03", 70)], "instruction type (Transfer)"),
            ([("8 bytes: 100_000_000", 300)], "amount")]),
    ]
    x0, rh, y = 170, 56, 0
    n = 0
    for title, fill, rows in sections:
        d.text(title, 0, y + 12)
        for cells, note in rows:
            x = x0
            for label, w in cells:
                d.box(label, x, y, w=w, h=48, fill=fill, min_pad=(14, 8), id=f"r{n}")
                n += 1
                x += w
            if note:
                d.text(note, x0 + 330, y + 11, color="gray")
            y += rh
        y += 26
    save(d, "raw-tx-bytes")


NEW = (account_fields, token_account_layout, instruction_transfer_sol, tx_structure,
       pda_bump, pda_runtime_check, ata_derivation, raw_tx_bytes)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    only = set(sys.argv[1:])
    for f in (eth_vs_solana, account_ownership, program_execution, parallel_execution, pda_vault,
              token_accounts, leader_processing, tx_lifecycle, solana_architecture) + NEW:
        if not only or f.__name__ in only:
            f()
