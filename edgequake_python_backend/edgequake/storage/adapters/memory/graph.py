# edgequake.storage.adapters.memory.graph — In-memory graph storage (1:1 with Rust MemoryGraphStorage)

from __future__ import annotations

import asyncio
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple

from edgequake.storage.types import GraphEdge, GraphNode, KnowledgeGraph
from edgequake.storage.traits import GraphStorage


def _edge_key(source: str, target: str) -> Tuple[str, str]:
    if source <= target:
        return (source, target)
    return (target, source)


class MemoryGraphStorage:
    """In-memory graph storage with adjacency lists."""

    def __init__(self, namespace: str) -> None:
        self._namespace = namespace
        self._nodes: Dict[str, Dict[str, Any]] = {}
        self._edges: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._adjacency: Dict[str, Set[str]] = {}
        self._lock = asyncio.Lock()

    def namespace(self) -> str:
        return self._namespace

    async def initialize(self) -> None:
        pass

    async def finalize(self) -> None:
        pass

    async def has_node(self, node_id: str) -> bool:
        async with self._lock:
            return node_id in self._nodes

    async def get_node(self, node_id: str) -> Optional[GraphNode]:
        async with self._lock:
            props = self._nodes.get(node_id)
            if props is None:
                return None
            return GraphNode(id=node_id, properties=dict(props))

    async def upsert_node(self, node_id: str, properties: Dict[str, Any]) -> None:
        async with self._lock:
            self._nodes[node_id] = dict(properties)
            self._adjacency.setdefault(node_id, set())

    async def delete_node(self, node_id: str) -> None:
        async with self._lock:
            self._nodes.pop(node_id, None)
            to_remove = [k for k in self._edges if node_id in k]
            for k in to_remove:
                self._edges.pop(k, None)
            self._adjacency.pop(node_id, None)
            for s in self._adjacency.values():
                s.discard(node_id)

    async def node_degree(self, node_id: str) -> int:
        async with self._lock:
            return len(self._adjacency.get(node_id, set()))

    async def node_degrees_batch(self, node_ids: List[str]) -> List[Tuple[str, int]]:
        async with self._lock:
            return [
                (nid, len(self._adjacency.get(nid, set())))
                for nid in node_ids
            ]

    async def get_all_nodes(self) -> List[GraphNode]:
        async with self._lock:
            return [
                GraphNode(id=nid, properties=dict(props))
                for nid, props in self._nodes.items()
            ]

    async def get_nodes_by_ids(self, node_ids: List[str]) -> List[GraphNode]:
        async with self._lock:
            return [
                GraphNode(id=nid, properties=dict(self._nodes[nid]))
                for nid in node_ids
                if nid in self._nodes
            ]

    async def get_nodes_batch(self, node_ids: List[str]) -> Dict[str, GraphNode]:
        nodes = await self.get_nodes_by_ids(node_ids)
        return {n.id: n for n in nodes}

    async def get_edges_for_nodes_batch(self, node_ids: List[str]) -> List[GraphEdge]:
        return await self.get_edges_for_node_set(node_ids, None, None)

    async def get_edges_for_node_set(
        self,
        node_ids: List[str],
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[GraphEdge]:
        node_set = set(node_ids)
        async with self._lock:
            out: List[GraphEdge] = []
            for (s, t), props in self._edges.items():
                if s not in node_set or t not in node_set:
                    continue
                if tenant_id and props.get("tenant_id") != tenant_id:
                    continue
                if workspace_id and props.get("workspace_id") != workspace_id:
                    continue
                out.append(GraphEdge(source=s, target=t, properties=dict(props)))
            return out

    async def get_nodes_with_degrees_batch(
        self, node_ids: List[str]
    ) -> List[Tuple[GraphNode, int, int]]:
        async with self._lock:
            result: List[Tuple[GraphNode, int, int]] = []
            for nid in node_ids:
                if nid not in self._nodes:
                    continue
                deg = len(self._adjacency.get(nid, set()))
                result.append(
                    (
                        GraphNode(id=nid, properties=dict(self._nodes[nid])),
                        deg,
                        deg,
                    )
                )
            return result

    async def upsert_nodes_batch(
        self, nodes: List[Tuple[str, Dict[str, Any]]]
    ) -> None:
        for node_id, properties in nodes:
            await self.upsert_node(node_id, properties)

    async def upsert_edges_batch(
        self, edges: List[Tuple[str, str, Dict[str, Any]]]
    ) -> None:
        for source, target, properties in edges:
            await self.upsert_edge(source, target, properties)

    async def get_popular_nodes_with_degree(
        self,
        limit: int,
        min_degree: Optional[int] = None,
        entity_type: Optional[str] = None,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[Tuple[GraphNode, int]]:
        async with self._lock:
            candidates: List[Tuple[GraphNode, int]] = []
            for nid, props in self._nodes.items():
                if entity_type and props.get("entity_type") != entity_type:
                    continue
                if tenant_id and props.get("tenant_id") != tenant_id:
                    continue
                if workspace_id and props.get("workspace_id") != workspace_id:
                    continue
                deg = len(self._adjacency.get(nid, set()))
                if min_degree is not None and deg < min_degree:
                    continue
                candidates.append((GraphNode(id=nid, properties=dict(props)), deg))
            candidates.sort(key=lambda x: -x[1])
            return candidates[:limit]

    async def has_edge(self, source: str, target: str) -> bool:
        async with self._lock:
            return _edge_key(source, target) in self._edges

    async def get_edge(self, source: str, target: str) -> Optional[GraphEdge]:
        async with self._lock:
            key = _edge_key(source, target)
            props = self._edges.get(key)
            if props is None:
                return None
            s, t = key
            return GraphEdge(source=s, target=t, properties=dict(props))

    async def upsert_edge(
        self, source: str, target: str, properties: Dict[str, Any]
    ) -> None:
        async with self._lock:
            key = _edge_key(source, target)
            self._edges[key] = dict(properties)
            self._adjacency.setdefault(source, set()).add(target)
            self._adjacency.setdefault(target, set()).add(source)

    async def delete_edge(self, source: str, target: str) -> None:
        async with self._lock:
            key = _edge_key(source, target)
            self._edges.pop(key, None)
            self._adjacency.get(source, set()).discard(target)
            self._adjacency.get(target, set()).discard(source)

    async def get_node_edges(self, node_id: str) -> List[GraphEdge]:
        async with self._lock:
            return [
                GraphEdge(source=s, target=t, properties=dict(props))
                for (s, t), props in self._edges.items()
                if s == node_id or t == node_id
            ]

    async def get_all_edges(self) -> List[GraphEdge]:
        async with self._lock:
            return [
                GraphEdge(source=s, target=t, properties=dict(props))
                for (s, t), props in self._edges.items()
            ]

    async def get_knowledge_graph(
        self, start_node: str, max_depth: int, max_nodes: int
    ) -> KnowledgeGraph:
        async with self._lock:
            visited: Set[str] = set()
            result_nodes: List[GraphNode] = []
            queue: deque = deque([(start_node, 0)])
            while queue:
                node_id, depth = queue.popleft()
                if node_id in visited or depth > max_depth or len(result_nodes) >= max_nodes:
                    continue
                visited.add(node_id)
                if node_id in self._nodes:
                    result_nodes.append(
                        GraphNode(id=node_id, properties=dict(self._nodes[node_id]))
                    )
                for nb in self._adjacency.get(node_id, set()):
                    if nb not in visited:
                        queue.append((nb, depth + 1))
            result_edges = [
                GraphEdge(source=s, target=t, properties=dict(props))
                for (s, t), props in self._edges.items()
                if s in visited and t in visited
            ]
            return KnowledgeGraph(
                nodes=result_nodes,
                edges=result_edges,
                is_truncated=len(visited) >= max_nodes,
            )

    async def get_popular_labels(self, limit: int) -> List[str]:
        async with self._lock:
            degs = [
                (nid, len(self._adjacency.get(nid, set())))
                for nid in self._nodes
            ]
            degs.sort(key=lambda x: -x[1])
            return [nid for nid, _ in degs[:limit]]

    async def search_labels(self, query: str, limit: int) -> List[str]:
        q = (query or "").lower()
        async with self._lock:
            return [
                nid for nid in self._nodes
                if q in nid.lower()
            ][:limit]

    async def search_nodes(
        self,
        query: str,
        limit: int,
        entity_type: Optional[str] = None,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[Tuple[GraphNode, int]]:
        q = (query or "").lower()
        async with self._lock:
            out: List[Tuple[GraphNode, int]] = []
            for nid, props in self._nodes.items():
                if q not in nid.lower() and q not in str(props.get("description", "")).lower():
                    continue
                if entity_type and props.get("entity_type") != entity_type:
                    continue
                if tenant_id and props.get("tenant_id") != tenant_id:
                    continue
                if workspace_id and props.get("workspace_id") != workspace_id:
                    continue
                deg = len(self._adjacency.get(nid, set()))
                out.append((GraphNode(id=nid, properties=dict(props)), deg))
            out.sort(key=lambda x: -x[1])
            return out[:limit]

    async def get_neighbors(self, node_id: str, depth: int) -> List[GraphNode]:
        if depth <= 0:
            return []
        async with self._lock:
            visited: Set[str] = set()
            queue: deque = deque([(node_id, 0)])
            while queue:
                nid, d = queue.popleft()
                if nid in visited or d > depth:
                    continue
                visited.add(nid)
                for nb in self._adjacency.get(nid, set()):
                    if nb not in visited:
                        queue.append((nb, d + 1))
            visited.discard(node_id)
            return [
                GraphNode(id=nid, properties=dict(self._nodes[nid]))
                for nid in visited
                if nid in self._nodes
            ]

    async def node_count(self) -> int:
        async with self._lock:
            return len(self._nodes)

    async def edge_count(self) -> int:
        async with self._lock:
            return len(self._edges)

    async def node_count_by_workspace(self, workspace_id: Any) -> int:
        return await self.node_count()

    async def edge_count_by_workspace(self, workspace_id: Any) -> int:
        return await self.edge_count()

    async def clear(self) -> None:
        async with self._lock:
            self._nodes.clear()
            self._edges.clear()
            self._adjacency.clear()

    async def clear_workspace(self, workspace_id: Any) -> Tuple[int, int]:
        """Clear nodes/edges for workspace (filter by workspace_id property). Returns (nodes_deleted, edges_deleted) (1:1 with Rust)."""
        ws_str = str(workspace_id)
        async with self._lock:
            node_ids_to_remove = [
                nid
                for nid, props in self._nodes.items()
                if props.get("workspace_id") == ws_str
            ]
            node_set = set(node_ids_to_remove)
            for nid in node_ids_to_remove:
                self._nodes.pop(nid, None)
                self._adjacency.pop(nid, None)
            nodes_deleted = len(node_ids_to_remove)
            edge_keys_to_remove = []
            for (s, t), props in self._edges.items():
                if s in node_set or t in node_set or props.get("workspace_id") == ws_str:
                    edge_keys_to_remove.append((s, t))
            for k in edge_keys_to_remove:
                self._edges.pop(k, None)
            for neighbors in self._adjacency.values():
                neighbors -= node_set
            return (nodes_deleted, len(edge_keys_to_remove))
