"use client";
import { useMemo } from "react";
import { Background, BaseEdge, Controls, ReactFlow, getStraightPath, type Edge, type EdgeProps, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { LightningGraph, RouteCandidate } from "@/types/api";

type RouteEdgeData = { hop: number; hops: number; onRoute: boolean };

function RouteEdge({ id, sourceX, sourceY, targetX, targetY, data, style }: EdgeProps<Edge<RouteEdgeData>>) {
  const [path] = getStraightPath({ sourceX, sourceY, targetX, targetY });
  const hop = data?.hop ?? 0; const hops = data?.hops ?? 1;
  const cycle = hops * 0.55 + 0.8;
  return (
    <>
      <BaseEdge id={id} path={path} style={style} />
      {data?.onRoute && (
        <>
          <path d={path} fill="none" stroke="#ffd84d" strokeWidth={8} strokeOpacity={0.12} />
          <circle r="5" fill="#fff6c9" style={{ filter: "drop-shadow(0 0 6px #ffd84d) drop-shadow(0 0 12px #f7931a)" }}>
            <animateMotion dur={`${cycle}s`} repeatCount="indefinite" path={path} keyPoints="0;0;1;1" keyTimes={`0;${((hop * 0.55) / cycle).toFixed(3)};${(((hop + 1) * 0.55) / cycle).toFixed(3)};1`} calcMode="linear" />
            <animate attributeName="opacity" dur={`${cycle}s`} repeatCount="indefinite" values="0;0;1;1;0;0" keyTimes={`0;${((hop * 0.55) / cycle).toFixed(3)};${((hop * 0.55 + 0.01) / cycle).toFixed(3)};${(((hop + 1) * 0.55) / cycle).toFixed(3)};${(((hop + 1) * 0.55 + 0.01) / cycle).toFixed(3)};1`} />
          </circle>
        </>
      )}
    </>
  );
}
const edgeTypes = { route: RouteEdge };

export function LightningGraphView({ graph, route, height = 540 }: { graph: LightningGraph; route?: RouteCandidate; height?: number }) {
  const { nodes, edges } = useMemo(() => {
    const hopIndex = new Map((route?.channel_ids ?? []).map((id, i) => [id, i]));
    const onRouteNodes = new Set(route?.nodes ?? []);
    const others = graph.nodes.filter((n) => n.node_id !== graph.source_node_id && n.node_id !== graph.target_node_id);
    const positions = new Map<string, { x: number; y: number }>();
    positions.set(graph.source_node_id, { x: -40, y: 260 });
    positions.set(graph.target_node_id, { x: 760, y: 260 });
    others.forEach((n, i) => {
      const angle = (i / others.length) * Math.PI * 2 - Math.PI / 2;
      const ring = i % 2 ? 1 : 0.62;
      positions.set(n.node_id, { x: 360 + Math.cos(angle) * 300 * ring, y: 260 + Math.sin(angle) * 230 * ring });
    });
    const flowNodes: Node[] = graph.nodes.map((n) => ({
      id: n.node_id,
      position: positions.get(n.node_id) ?? { x: 0, y: 0 },
      data: { label: n.node_id === graph.source_node_id ? `⚡ You · ${n.alias ?? n.node_id}` : n.node_id === graph.target_node_id ? `🎯 ${n.alias ?? n.node_id}` : n.alias ?? n.node_id },
      className: `ln-node ${n.node_id === graph.source_node_id ? "source" : n.node_id === graph.target_node_id ? "target" : onRouteNodes.has(n.node_id) ? "on-route" : ""}`,
    }));
    const flowEdges: Edge<RouteEdgeData>[] = graph.channels.map((c) => {
      const hop = hopIndex.get(c.channel_id);
      const onRoute = hop !== undefined;
      return {
        id: c.channel_id, source: c.source, target: c.target, type: "route",
        data: { hop: hop ?? 0, hops: route?.channel_ids.length ?? 1, onRoute },
        zIndex: onRoute ? 10 : 0,
        style: { stroke: onRoute ? "#ffd84d" : c.enabled ? "rgba(124,136,156,.28)" : "rgba(255,93,115,.35)", strokeWidth: onRoute ? 3 : Math.max(0.8, Math.min(2.4, c.available_liquidity_sat / 600000)), strokeDasharray: c.enabled ? undefined : "4 4", transition: "stroke .4s" },
      };
    });
    return { nodes: flowNodes, edges: flowEdges };
  }, [graph, route]);

  return (
    <div className="flow-canvas" style={{ height }}>
      <ReactFlow nodes={nodes} edges={edges} edgeTypes={edgeTypes} fitView minZoom={0.2} nodesConnectable={false} proOptions={{ hideAttribution: true }}>
        <Background color="rgba(148,170,205,.12)" gap={24} size={1} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
