"""Multi-part payments by minimum-cost flow (Pickhardt-Richter style).

The earlier `min_cost_flow_route` sent one indivisible unit, so it could only find single paths
whose every channel carried the whole amount. On the real 2023 Lightning graph, min-cost-flow MPP
delivered 99% of 1M-sat payments against 67% for the best single-path router (paper, RQ4). This
router splits the payment:

* flow is measured in units of 1% of the amount; each channel's capacity is its available
  liquidity in units;
* each unit's cost is its proportional fee plus an uncertainty cost that grows with the share of
  the channel's liquidity already used (convex, linearised in `pieces` segments, so the solver
  spreads load instead of saturating one channel);
* the flow is decomposed into paths (cancelling zero-cost cycles, the bug found in the research
  baseline), small parts are merged up to `max_parts`, and each part is returned as a RoutePart.
"""

from math import ceil, log
from time import perf_counter

import networkx as nx

from app.algorithms.routing.common import (
    build_liquidity_graph,
    fallback_route_success_probability,
    rejected_route,
    routing_fee_sat,
    source_target_or_defaults,
)
from app.algorithms.routing.uncertainty_router import attempt_cost_sat
from app.core.schemas import LightningGraphData, RouteCandidate, RoutePart, RoutingWeights

UNITS = 100


def _decompose(flow: dict[str, dict[str, int]], source: str, target: str) -> list[tuple[list[str], int]]:
    """Split an s-t flow into paths, cancelling cycles when met."""
    residual = {u: {v: f for v, f in nbrs.items() if f > 0} for u, nbrs in flow.items()}
    paths = []
    while True:
        path, pos, v = [source], {source: 0}, source
        while v != target:
            nxt = next((w for w, f in residual.get(v, {}).items() if f > 0), None)
            if nxt is None:
                return paths
            path.append(nxt)
            if nxt in pos:  # cycle: cancel it
                cyc = path[pos[nxt]:]
                f = min(residual[a][b] for a, b in zip(cyc, cyc[1:]))
                for a, b in zip(cyc, cyc[1:]):
                    residual[a][b] -= f
                del path[pos[nxt] + 1:]
                pos = {n: i for n, i in pos.items() if i <= pos[nxt]}
                v = nxt
                continue
            pos[nxt] = len(path) - 1
            v = nxt
        f = min(residual[a][b] for a, b in zip(path, path[1:]))
        for a, b in zip(path, path[1:]):
            residual[a][b] -= f
        paths.append((path, f))


def _normalized_score(graph_data: LightningGraphData, parts: list[RoutePart]) -> float:
    """Amount-weighted mean of each part's shared normalized route score, so MPP routes rank on
    the same scale as single-path routes."""
    total = sum(p.amount_sat for p in parts)
    score = 0.0
    for part in parts:
        g = build_liquidity_graph(graph_data, part.amount_sat, RoutingWeights())
        edges = [g.get_edge_data(a, b) for a, b in zip(part.nodes, part.nodes[1:])]
        score += part.amount_sat / total * sum(e["score"] for e in edges if e)
    return round(score, 6)


def multipart_route(
    graph_data: LightningGraphData,
    payment_amount_sat: int,
    weights=None,
    source_node_id: str | None = None,
    target_node_id: str | None = None,
    *,
    max_parts: int = 8,
    pieces: int = 4,
) -> RouteCandidate:
    """Solve a min-cost flow for the whole amount and return it as up to `max_parts` HTLCs."""
    started_at = perf_counter()
    source, target = source_target_or_defaults(graph_data, source_node_id, target_node_id)
    unit = payment_amount_sat / UNITS
    best: dict[tuple[str, str], object] = {}
    for ch in graph_data.channels:
        if not ch.enabled or ch.available_liquidity_sat < unit:
            continue
        key = (ch.source, ch.target)
        if key not in best or ch.fee_rate_ppm < best[key].fee_rate_ppm:
            best[key] = ch
    if not best:
        return rejected_route("multipart_mcf", started_at, "No enabled channels with liquidity")
    kappa = attempt_cost_sat(payment_amount_sat)
    g = nx.DiGraph()
    g.add_node(source, demand=-UNITS)
    g.add_node(target, demand=UNITS)
    aux = 0
    for (a, b), ch in best.items():
        cap_units = int(ch.available_liquidity_sat // unit)
        if cap_units <= 0:
            continue
        fee_cost = ch.fee_rate_ppm * unit / 1_000_000
        hist = -log(max(ch.historical_success_rate, 1e-6)) * kappa / UNITS
        step = max(1, ceil(cap_units / pieces))
        used = 0
        for k in range(pieces):
            cap_k = min(step, cap_units - used)
            if cap_k <= 0:
                break
            # marginal uncertainty cost of using the k-th slice of this channel's liquidity
            unc = kappa * (k + 1) / (pieces * cap_units)
            cost = int(round((fee_cost + hist + unc) * 1_000))
            # parallel arcs need auxiliary nodes in a DiGraph
            mid = f"__mpp_{aux}"
            aux += 1
            g.add_edge(a, mid, capacity=cap_k, weight=cost)
            g.add_edge(mid, b, capacity=cap_k, weight=0)
            used += cap_k
    if source not in g or target not in g:
        return rejected_route("multipart_mcf", started_at, "Source or target node is unavailable")
    try:
        flow = nx.min_cost_flow(g)
    except (nx.NetworkXUnfeasible, nx.NetworkXError):
        return rejected_route("multipart_mcf", started_at, "Total liquidity to the target is below the amount")
    # collapse auxiliary nodes back to channel-level flow
    channel_flow: dict[str, dict[str, int]] = {}
    for u, nbrs in flow.items():
        if u.startswith("__mpp_"):
            continue
        for mid, f in nbrs.items():
            if f <= 0:
                continue
            v = mid
            if mid.startswith("__mpp_"):
                v = next(iter(flow[mid]))
            channel_flow.setdefault(u, {})
            channel_flow[u][v] = channel_flow[u].get(v, 0) + f
    paths = sorted(_decompose(channel_flow, source, target), key=lambda pf: -pf[1])
    if not paths:
        return rejected_route("multipart_mcf", started_at, "Flow decomposition produced no path")
    if len(paths) > max_parts:  # merge the smallest parts into the largest ones that can carry them
        kept, rest = paths[:max_parts], paths[max_parts:]
        for path, f in rest:
            for i, (kp, kf) in enumerate(kept):
                if all(best[(a, b)].available_liquidity_sat >= (kf + f) * unit for a, b in zip(kp, kp[1:])):
                    kept[i] = (kp, kf + f)
                    break
            else:
                return rejected_route("multipart_mcf", started_at, f"Payment needs more than {max_parts} parts")
        paths = kept
    parts: list[RoutePart] = []
    remaining = payment_amount_sat
    for i, (path, f) in enumerate(paths):
        amount = remaining if i == len(paths) - 1 else int(round(f * unit))
        remaining -= amount
        chans = [best[(a, b)] for a, b in zip(path, path[1:])]
        # the same per-route estimator every other router uses, so rankings stay comparable
        p = fallback_route_success_probability(chans, amount)
        parts.append(RoutePart(
            nodes=path,
            channel_ids=[c.channel_id for c in chans],
            amount_sat=amount,
            routing_fee_sat=round(sum(routing_fee_sat(c, amount) for c in chans), 4),
            success_probability=round(p, 4),
        ))
    success = 1.0
    for part in parts:
        success *= part.success_probability
    success = round(min(0.999, max(0.01, success)), 4)
    main = max(parts, key=lambda pt: pt.amount_sat)
    used_channels = {cid for pt in parts for cid in pt.channel_ids}
    by_id = {c.channel_id: c for c in best.values()}
    return RouteCandidate(
        nodes=main.nodes,
        channel_ids=main.channel_ids,
        hop_count=max(len(pt.channel_ids) for pt in parts),
        routing_fee_sat=round(sum(pt.routing_fee_sat for pt in parts), 4),
        latency_ms=round(max(sum(by_id[c].latency_ms for c in pt.channel_ids) for pt in parts), 2),
        minimum_liquidity_sat=min(by_id[c].available_liquidity_sat for c in used_channels),
        predicted_success_probability=success,
        failure_risk=round(1 - success, 4),
        total_route_score=_normalized_score(graph_data, parts),
        feasible=True,
        algorithm="multipart_mcf",
        runtime_ms=round((perf_counter() - started_at) * 1_000, 3),
        parts=parts,
    )
