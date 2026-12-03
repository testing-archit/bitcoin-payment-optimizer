"""Load a real Lightning Network gossip snapshot (Valko & Marx Gomez, Harvard Dataverse,
doi:10.7910/DVN/2OAVO6, CC BY 4.0; derived from lnresearch/topology) into compact arrays.

Gossip does not carry channel capacity (that needs the funding output on-chain), so the
per-channel capacity is approximated by the larger htlc_maximum_msat of its two directions,
a standard proxy (LND defaults htlc_max to ~99% of capacity). The approximation is stated in
the paper's threats to validity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import networkx as nx
import numpy as np

import common

SNAPSHOT_DIR = common.DATA / "lightning"


@dataclass
class Channel:
    scid: str
    src: int
    dst: int
    base_msat: int
    ppm: int
    cltv: int
    htlc_max_sat: int
    capacity_sat: int = 0
    pair: int = -1  # index of the reverse direction, -1 if one-directional
    age_blocks: int = 0


@dataclass
class LNGraph:
    snapshot: str
    node_keys: list[str]
    channels: list[Channel]
    out_edges: dict[int, list[int]] = field(default_factory=dict)
    tip_height: int = 0

    def nx_graph(self) -> nx.DiGraph:
        g = nx.DiGraph()
        for i, c in enumerate(self.channels):
            # keep the cheapest parallel edge per (src,dst) for path search
            if g.has_edge(c.src, c.dst) and g[c.src][c.dst]["ch"] is not None:
                old = self.channels[g[c.src][c.dst]["ch"]]
                if old.capacity_sat >= c.capacity_sat:
                    continue
            g.add_edge(c.src, c.dst, ch=i)
        return g


_num = re.compile(r"^\s+(\w+) (.+)$")


def parse_gml(path: Path) -> tuple[list[str], list[dict]]:
    nodes: list[str] = []
    edges: list[dict] = []
    current: dict | None = None
    kind = None
    depth = 0
    with open(path) as f:
        for line in f:
            s = line.strip()
            if s == "node [" and depth == 1:
                kind, current, depth = "node", {}, 2
                continue
            if s == "edge [" and depth == 1:
                kind, current, depth = "edge", {}, 2
                continue
            if s == "graph [":
                depth = 1
                continue
            if s.endswith("[") and depth >= 2:
                depth += 1
                continue
            if s == "]":
                if depth == 2:
                    if kind == "node":
                        nodes.append(current)
                    else:
                        edges.append(current)
                    current = None
                depth -= 1
                continue
            if depth == 2 and current is not None:
                m = _num.match(line)
                if m:
                    key, value = m.group(1), m.group(2)
                    current[key] = value.strip('"')
    node_keys = [None] * len(nodes)
    for n in nodes:
        node_keys[int(n["id"])] = n["label"]
    return node_keys, edges


def load(snapshot: str = "20230716") -> LNGraph:
    path = SNAPSHOT_DIR / f"{snapshot}.gml.geo"
    node_keys, raw_edges = parse_gml(path)
    channels: list[Channel] = []
    by_scid: dict[str, list[int]] = {}
    for e in raw_edges:
        scid = e["scid"].split("/")[0]
        if scid in by_scid:
            continue
        htlc_max = int(e.get("htlc_maximum_msat", 0)) // 1000
        if htlc_max <= 0:
            continue
        a, b = int(e["source"]), int(e["target"])
        # The snapshot keeps ONE policy per channel (both directions collapsed). We model the
        # channel as bidirectional with that policy in both directions; balances stay
        # direction-specific (b and capacity - b) in the payment simulation.
        idx = []
        for src, dst in ((a, b), (b, a)):
            idx.append(len(channels))
            channels.append(Channel(
                scid=scid, src=src, dst=dst,
                base_msat=int(e.get("fee_base_msat", 0)),
                ppm=int(e.get("fee_proportional_millionths", 0)),
                cltv=int(e.get("cltv_expiry_delta", 40)),
                htlc_max_sat=htlc_max,
            ))
        by_scid[scid] = idx
    heights = []
    for scid, idx in by_scid.items():
        cap = max(channels[i].htlc_max_sat for i in idx)
        try:
            height = int(scid.split("x")[0])
        except ValueError:
            height = 0
        heights.append(height)
        for i in idx:
            channels[i].capacity_sat = cap
            channels[i].age_blocks = height  # converted to age below
        if len(idx) == 2:
            channels[idx[0]].pair, channels[idx[1]].pair = idx[1], idx[0]
    tip = max(heights)
    for c in channels:
        c.age_blocks = max(0, tip - c.age_blocks)
    graph = LNGraph(snapshot, node_keys, channels, tip_height=tip)
    for i, c in enumerate(channels):
        graph.out_edges.setdefault(c.src, []).append(i)
    return graph


def largest_scc_nodes(graph: LNGraph) -> list[int]:
    g = graph.nx_graph()
    return sorted(max(nx.strongly_connected_components(g), key=len))


def stats(graph: LNGraph) -> dict:
    caps = np.array([c.capacity_sat for c in graph.channels])
    ppm = np.array([c.ppm for c in graph.channels])
    base = np.array([c.base_msat for c in graph.channels])
    scc = largest_scc_nodes(graph)
    return {
        "snapshot": graph.snapshot,
        "nodes": len(graph.node_keys),
        "directed_channels": len(graph.channels),
        "channels": len({c.scid for c in graph.channels}),
        "bidirectional_share": float(np.mean([c.pair >= 0 for c in graph.channels])),
        "largest_scc_nodes": len(scc),
        "capacity_proxy_median_sat": float(np.median(caps)),
        "capacity_proxy_total_btc": float(sum({c.scid: c.capacity_sat for c in graph.channels}.values()) / 1e8),
        "ppm_median": float(np.median(ppm)),
        "base_msat_median": float(np.median(base)),
        "tip_height": graph.tip_height,
    }


if __name__ == "__main__":
    import json, time
    t = time.time()
    g = load()
    print(json.dumps(stats(g), indent=1), time.time() - t)
