"""Liquidity-filtered Lightning routing endpoints."""

from fastapi import APIRouter, HTTPException

from app.algorithms.routing.bfs_router import bfs_route
from app.algorithms.routing.dijkstra_router import dijkstra_route
from app.algorithms.routing.k_shortest_router import k_shortest_routes
from app.algorithms.routing.min_cost_flow_router import min_cost_flow_route
from app.algorithms.routing.multipart_router import multipart_route
from app.algorithms.routing.uncertainty_router import uncertainty_priced_route
from app.core.schemas import (
    RoutingCompareRequest,
    RoutingCompareResponse,
    RoutingFindRequest,
    RoutingFindResponse,
)

router = APIRouter(prefix="/routing", tags=["routing"])


def find_routes(request: RoutingFindRequest) -> list:
    shared = {
        "graph_data": request.lightning_graph,
        "payment_amount_sat": request.payment_amount_sat,
        "weights": request.weights,
        "source_node_id": request.source_node_id,
        "target_node_id": request.target_node_id,
    }
    if request.algorithm == "bfs":
        return [bfs_route(**shared)]
    if request.algorithm == "dijkstra":
        return [dijkstra_route(**shared)]
    if request.algorithm == "k_shortest":
        return k_shortest_routes(**shared, k=request.k)
    if request.algorithm == "min_cost_flow":
        return [min_cost_flow_route(**shared)]
    if request.algorithm == "paygraph_up":
        return [uncertainty_priced_route(**shared)]
    if request.algorithm == "multipart":
        return [multipart_route(**shared)]
    raise HTTPException(
        status_code=422,
        detail="algorithm must be bfs, dijkstra, k_shortest, min_cost_flow, paygraph_up, or multipart",
    )


@router.post("/find", response_model=RoutingFindResponse)
def find_route(request: RoutingFindRequest) -> RoutingFindResponse:
    """Find one or more routes after strictly excluding unusable Lightning channels."""
    return RoutingFindResponse(routes=find_routes(request))


@router.post("/compare", response_model=RoutingCompareResponse)
def compare_routes(request: RoutingCompareRequest) -> RoutingCompareResponse:
    """Run routing algorithms against one identical simulated payment graph."""
    shared = {
        "graph_data": request.lightning_graph,
        "payment_amount_sat": request.payment_amount_sat,
        "weights": request.weights,
        "source_node_id": request.source_node_id,
        "target_node_id": request.target_node_id,
    }
    routes = [
        bfs_route(**shared),
        dijkstra_route(**shared),
        min_cost_flow_route(**shared),
        uncertainty_priced_route(**shared),
        multipart_route(**shared),
        *k_shortest_routes(**shared, k=request.k),
    ]
    return RoutingCompareResponse(routes=routes)
