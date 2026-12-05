#!/usr/bin/env python3
"""Excalidraw diagrams for content/posts/linux-container-networking-deep-dive.

Usage: SD_DIAGRAM_DIR=/path/to/tools/excalidraw python3 scripts/excalidraw/linux_container_networking_deep_dive.py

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
                   "content", "posts", "linux-container-networking-deep-dive", "static")


def save(d, name):
    base = os.path.join(OUT, name)
    d.save(base + ".excalidraw", svg=base + ".svg")
    print("  ", name)


def netfilter_packet_flow():
    d = Diagram()
    W, H = 200, 64

    def hook(name, x, y):
        return d.box(name, x, y, w=W, h=H, fill="blue")

    pre = hook("PREROUTING", 300, 80)
    route = d.box("routing\ndecision", 310, 230, w=180, h=84, fill="yellow", dashed=True)
    inp = hook("INPUT", 0, 400)
    fwd = hook("FORWARD", 600, 400)
    proc = d.service("local process", 0, 550, w=W, h=80)
    outp = hook("OUTPUT", 0, 720)
    post = hook("POSTROUTING", 600, 720)

    d.text("packet arrives", 330, 0)
    d.arrow((400, 32), pre)
    d.arrow(pre, route)
    d.arrow(route, inp, "for this host", from_side="left", to_side="top",
            via=[(100, 272)], label_at=(120, 232))
    d.arrow(route, fwd, "passing through", from_side="right", to_side="top",
            via=[(700, 272)], label_at=(520, 232))
    d.arrow(inp, proc)
    d.arrow(proc, outp, "locally generated\npacket", label_at=(135, 645))
    d.arrow(outp, post)
    d.arrow(fwd, post)
    d.arrow(post, (700, 860))
    d.text("packet leaves", 635, 870)
    d.text("DNAT", 520, 98)
    d.text("SNAT", 820, 738)
    save(d, "netfilter-packet-flow")


def listbox(d, text, x, y, w, h, **kw):
    """Box with a left-aligned title + bullet list, inset from the border."""
    n = d.box("", x, y, w=w, h=h, **kw)
    d.text(text, x + 22, y + 16)
    return n


def networking_stack():
    d = Diagram()
    layers = ["Your Application", "Kubernetes Services", "CNI Plugin (Cilium / Calico)",
              "Overlay Network (VXLAN) or Direct Routing", "iptables / nftables / eBPF",
              "Linux Kernel"]
    for i, name in enumerate(layers):
        d.box(name, 0, i * 76, w=560, h=64, fill="gray" if i == len(layers) - 1 else None)
    save(d, "container-networking-stack")


def multi_host():
    d = Diagram()
    for i, (host, pod) in enumerate([("Host A (10.0.0.1)", "Pod 10.244.1.5"),
                                     ("Host B (10.0.0.2)", "Pod 10.244.2.8")]):
        x = i * 420
        p = d.box(pod, x, 0, w=240, h=64, fill="yellow", id=f"pod{i}")
        b = d.box("bridge", x + 40, 130, w=160, h=60, id=f"br{i}")
        e = d.box("eth0", x + 40, 250, w=160, h=60, id=f"eth{i}")
        d.arrow(p, b, head="")
        d.arrow(b, e, head="")
        d.group(host, [p, b, e], padding=30)
    net = d.box("Network", 170, 420, w=320, h=64, dashed=True)
    d.arrow("eth0", net, head="", to_side="left", from_side="bottom", via=[(120, 452)])
    d.arrow("eth1", net, head="", to_side="right", from_side="bottom", via=[(540, 452)])
    d.text("knows 10.0.0.1 and 10.0.0.2,\nnothing about 10.244.x.x", 170, 510)
    save(d, "multi-host-pods")


def vxlan_encapsulation():
    d = Diagram()
    H = 100

    def row(parts, x, y, prefix):
        nodes = []
        for i, (label, w, fill) in enumerate(parts):
            nodes.append(d.box(label, x, y, w=w, h=H, fill=fill, id=f"{prefix}{i}", min_pad=(16, 10)))
            x += w
        return nodes

    inner = [("Eth\nHdr", 80, "yellow"), ("IP header\nsrc 10.244.1.5\ndst 10.244.2.8", 190, "yellow"),
             ("TCP", 80, "yellow"), ("Payload", 120, "yellow")]
    outer = [("Outer\nEth", 100, "blue"), ("Outer IP\nsrc 10.0.0.1\ndst 10.0.0.2", 170, "blue"),
             ("UDP\n4789", 90, "blue"), ("VXLAN\nVNI", 100, "blue")]
    x_in = sum(w for _, w, _ in outer)
    d.text("Original packet (from pod)", x_in, 0)
    row(inner, x_in, 40, "a")
    d.text("After VXLAN encapsulation", 0, 270)
    row(outer, 0, 310, "o")
    b = row(inner, x_in, 310, "b")
    d.arrow((x_in + 235, 150), (x_in + 235, 300), color="gray", dashed=True)
    d.text("copied in unchanged", x_in + 250, 200, color="gray")
    d.text("pod IPs travel inside, the physical network only sees node IPs", 0, 440)
    save(d, "vxlan-encapsulation")


def vtep_flow():
    d = Diagram()
    lanes = ["Pod A\n10.244.1.5", "VTEP A\n10.0.0.1", "VTEP B\n10.0.0.2", "Pod B\n10.244.2.8"]
    xs = []
    for i, name in enumerate(lanes):
        x = i * 280
        d.box(name, x, 0, w=180, h=80, fill="blue" if i in (1, 2) else None, id=f"lane{i}")
        cx = x + 90
        xs.append(cx)
        d.arrow((cx, 90), (cx, 470), head="", color="gray", width=1)
    d.arrow((xs[0], 200), (xs[1], 200))
    d.text("packet to\n10.244.2.8", xs[0] + 20, 140)
    d.arrow((xs[1], 320), (xs[2], 320), color="blue")
    d.text("encapsulate\nUDP to 10.0.0.2:4789", xs[1] + 20, 260, color="blue")
    d.arrow((xs[2], 430), (xs[3], 430))
    d.text("decapsulate", xs[2] + 20, 395)
    save(d, "vtep-flow")


def ebpf_pipeline():
    d = Diagram()
    W = 440
    prog = d.box("Your eBPF program (C)", 0, 0, w=W, h=64, id="prog")
    llvm = d.box("LLVM compiler", 0, 120, w=W, h=64, id="llvm")
    bc = d.box("eBPF bytecode", 0, 240, w=W, h=64, fill="yellow", id="bc")
    d.arrow(prog, llvm)
    d.arrow(llvm, bc)
    d.group("User space", [prog, llvm, bc], padding=30)
    ver = listbox(d, "eBPF verifier\n- no infinite loops\n- no out-of-bounds memory access\n"
                  "- no dangerous kernel functions", 0, 520, W, 150, fill="blue", id="ver")
    jit = d.box("JIT compiler\nbytecode to native machine code", 0, 730, w=W, h=84, id="jit")
    hook = d.box("Attached to kernel hook\n(XDP, tc, kprobe, tracepoint, etc.)", 0, 874, w=W, h=84, id="hook")
    d.arrow(ver, jit)
    d.arrow(jit, hook)
    d.group("Kernel space", [ver, jit, hook], padding=30)
    d.arrow(bc, ver, from_side="bottom", to_side="top", from_offset=(130, 0), to_offset=(130, 0))
    d.text("bpf() syscall", 370, 385)
    save(d, "ebpf-load-pipeline")


def ebpf_hooks():
    d = Diagram()
    W = 240
    d.text("packet arrives", 50, 0)
    xdp = d.box("XDP\n(eXpress Data Path)", 0, 70, w=W, h=84, fill="blue", id="xdp")
    tci = d.box("tc ingress\n(Traffic Control)", 0, 240, w=W, h=84, fill="blue", id="tci")
    nf = d.box("Netfilter / iptables", 0, 410, w=W, h=64, id="nf")
    rt = d.box("routing decision", 0, 560, w=W, h=64, fill="yellow", dashed=True, id="rt")
    tce = d.box("tc egress", 0, 710, w=W, h=64, fill="blue", id="tce")
    d.arrow((W / 2, 32), xdp)
    for a, b in [(xdp, tci), (tci, nf), (nf, rt), (rt, tce)]:
        d.arrow(a, b)
    d.arrow(tce, (W / 2, 850))
    d.text("packet sent", 60, 860)
    d.text("earliest possible hook, before SKB allocation\ncan DROP, PASS, TX, REDIRECT, or ABORTED\n"
           "runs at driver level, ~10M packets/sec possible", 290, 62)
    d.text("after SKB (socket buffer) allocation\nfull packet parsing available\n"
           "can modify, redirect, or drop", 290, 232)
    d.text("before packet leaves", 290, 727)
    save(d, "ebpf-network-hooks")


def calico_bgp():
    d = Diagram()
    router = d.box("Physical network / router\n10.244.1.0/24 via 10.0.0.1\n10.244.2.0/24 via 10.0.0.2",
                   190, 0, w=420, h=120, id="router")
    hosts = []
    for i, (name, cidr, pod) in enumerate([("Host A  10.0.0.1", "10.244.1.0/24", "Pod 10.244.1.5"),
                                           ("Host B  10.0.0.2", "10.244.2.0/24", "Pod 10.244.2.8")]):
        x = i * 520
        bird = d.box(f"BIRD (BGP)\nannounces\n{cidr}", x, 290, w=280, h=110, fill="blue", id=f"bird{i}")
        p = d.box(pod, x, 450, w=280, h=64, fill="yellow", id=f"pod{i}")
        d.group(name, [bird, p], padding=30)
        hosts.append(x + 140)
    d.arrow("bird0", "bird1", "BGP", both=True, color="blue", label_side="above")
    d.arrow((270, 128), (270, 222), head="")
    d.arrow((530, 128), (530, 222), head="")
    save(d, "calico-bgp")


def calico_architecture():
    d = Diagram()
    api = d.box("Kubernetes API", 220, 0, w=380, h=64, id="api")
    kc = d.box("calico/kube-controllers\nsyncs network policies from K8s to Calico", 120, 130,
               w=580, h=84, id="kc")
    d.arrow(api, kc)
    cols = [(0, 330), (390, 190), (640, 190)]
    for i, (x, w) in enumerate(cols):
        if i == 0:
            felix = listbox(d, "Felix (per node)\n- programs routes\n- programs iptables/eBPF\n"
                            "- enforces policies", x, 340, w, 150, fill="blue", id=f"felix{i}")
            bird = d.box("BIRD (BGP) daemon", x, 520, w=w, h=64, id=f"bird{i}")
        else:
            felix = d.box("Felix", x, 340, w=w, h=150, fill="blue", id=f"felix{i}")
            bird = d.box("BIRD", x, 520, w=w, h=64, id=f"bird{i}")
        d.group(None, [felix, bird], padding=20)
        d.arrow(kc, (x + w / 2, 318), from_side="bottom", from_offset=(x + w / 2 - 410, 0))
    save(d, "calico-architecture")


def cilium_architecture():
    d = Diagram()
    api = d.box("Kubernetes API", 260, 0, w=380, h=64, id="api")
    op = listbox(d, "Cilium Operator\n- manages CiliumNode CRDs\n- IPAM allocation\n- garbage collection",
                 270, 120, 360, 150, id="op")
    d.arrow(api, op)
    cols = [(0, 330), (420, 200), (700, 200)]
    agents = []
    for i, (x, w) in enumerate(cols):
        if i == 0:
            agents.append(listbox(d, "Cilium Agent (per node)\n- loads eBPF programs\n- manages eBPF maps\n"
                                  "- identity management", x, 340, w, 150, fill="blue", id=f"agent{i}"))
        else:
            agents.append(d.box("Agent", x, 340, w=w, h=150, fill="blue", id=f"agent{i}"))
        d.arrow(op, agents[-1], from_side="bottom", to_side="top")
    kern = d.box("", 0, 580, w=900, h=300, id="kern")
    for a in agents:
        d.arrow(a, (a.x + a.w / 2 if a.x is not None else 0, 578))
    d.text("eBPF programs in kernel", 330, 600)
    stages = [("XDP", 100), ("tc ingress", 150), ("Routing", 130), ("tc egress", 140)]
    x = 60
    prev = None
    for i, (name, w) in enumerate(stages):
        n = d.box(name, x, 660, w=w, h=60, fill="yellow", id=f"st{i}")
        if prev:
            d.arrow(prev, n)
        prev = n
        x += w + 70
    d.text("eBPF maps:\n- endpoint map (pod identity -> IP)\n- policy map (identity -> allowed identities)\n"
           "- NAT map (service VIP -> backend pods)\n- connection tracking map", 60, 750)
    save(d, "cilium-architecture")


def identity_policy():
    d = Diagram()
    fe = d.box("frontend\nID: 12345", 0, 0, w=200, h=84, id="fe")
    be = d.box("backend\nID: 12346", 420, 0, w=200, h=84, id="be")
    d.arrow(fe, be)
    pm = d.box("Policy map\n{12345 -> 12346: ALLOW}", 160, 190, w=300, h=84, fill="blue", id="pm")
    d.arrow((310, 50), pm, "allowed?", dashed=True, color="gray", label_side="right")
    save(d, "cilium-identity-policy")


def service_mesh():
    d = Diagram()
    d.text("Traditional service mesh", 0, -40)
    app1 = d.box("App", 40, 90, w=150, h=70, id="app1")
    env1 = d.box("Envoy\nsidecar", 270, 80, w=170, h=90, fill="orange", id="env1")
    d.arrow(app1, env1)
    d.group("Pod", [app1, env1], padding=30)
    d.arrow(env1, (720, 125))
    d.text("Network", 735, 112)
    d.text("extra container, extra latency, extra memory", 10, 230, color="red")

    d.text("Cilium service mesh", 0, 300)
    app2 = d.box("App", 40, 420, w=150, h=70, id="app2")
    d.group("Pod", [app2], padding=30)
    ebpf = d.box("eBPF in kernel\nL3/L4", 330, 410, w=220, h=90, fill="blue", id="ebpf")
    d.arrow(app2, ebpf)
    d.arrow(ebpf, (720, 455))
    d.text("Network", 735, 442)
    envoy = d.box("Envoy, one per node\nL7", 330, 610, w=220, h=90, fill="orange", id="env2")
    d.arrow(ebpf, envoy, "HTTP / gRPC that\nneeds L7", dashed=True, label_side="right")
    save(d, "sidecar-vs-cilium-mesh")


def migration_path():
    d = Diagram()
    steps = ["iptables / kube-proxy", "Calico (iptables)", "Calico (eBPF) or Cilium", "Cilium"]
    why = ["scale issues, need policies", "need better performance, observability",
           "need L7 policies, service mesh"]
    nodes = [d.box(s, 0, i * 170, w=300, h=64, fill="blue" if i == 3 else None, id=f"m{i}")
             for i, s in enumerate(steps)]
    for i in range(3):
        d.arrow(nodes[i], nodes[i + 1])
        d.text(why[i], 175, i * 170 + 100)
    save(d, "migration-path")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Excalidraw diagrams:")
    netfilter_packet_flow()
    for f in (networking_stack, multi_host, vxlan_encapsulation, vtep_flow, ebpf_pipeline,
              ebpf_hooks, calico_bgp, calico_architecture, cilium_architecture, identity_policy,
              service_mesh, migration_path):
        f()
