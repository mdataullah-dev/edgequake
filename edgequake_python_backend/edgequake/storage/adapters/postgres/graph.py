# edgequake.storage.adapters.postgres.graph — Apache AGE graph storage (1:1 with Rust PostgresAGEGraphStorage)

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from edgequake.storage.error import Database, StorageError
from edgequake.storage.types import GraphEdge, GraphNode, KnowledgeGraph
from edgequake.storage.traits import GraphStorage

from .config import PostgresConfig
from .connection import PostgresPool


def _escape_cypher(s: str) -> str:
    return (
        s.replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def _value_to_cypher(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return "'" + _escape_cypher(v) + "'"
    if isinstance(v, list):
        return "[" + ", ".join(_value_to_cypher(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {_value_to_cypher(val)}" for k, val in v.items()) + "}"
    return "null"


def _properties_to_cypher(props: Dict[str, Any]) -> str:
    if not props:
        return "{}"
    return "{" + ", ".join(f"{k}: {_value_to_cypher(v)}" for k, v in props.items()) + "}"


class PostgresAGEGraphStorage:
    """PostgreSQL graph storage using Apache AGE (Cypher)."""

    def __init__(self, config: PostgresConfig, graph_name: Optional[str] = None) -> None:
        self._pool = PostgresPool(config)
        self._namespace = config.namespace
        self._graph_name = graph_name or f"eq_{config.table_prefix()}"

    def namespace(self) -> str:
        return self._namespace

    async def _cypher_execute(self, cypher: str) -> None:
        pool = await self._pool.get()
        # AGE: run Cypher and consume result
        sql = f"SELECT * FROM cypher('{self._graph_name}', $$ {cypher} $$) AS (a agtype)"
        await pool.execute(sql)

    async def _cypher_query(self, cypher: str, columns: List[str]) -> List[Dict[str, Any]]:
        pool = await self._pool.get()
        select_clause = ", ".join(f"agtype_to_json({c}) AS {c}" for c in columns)
        as_clause = ", ".join(f"{c} agtype" for c in columns)
        sql = f"SELECT {select_clause} FROM cypher('{self._graph_name}', $$ {cypher} $$) AS ({as_clause})"
        rows = await pool.fetch(sql)
        return [dict(r) for r in rows]

    async def _create_graph(self) -> None:
        pool = await self._pool.get()
        try:
            await pool.execute("LOAD 'age'")
        except Exception:
            pass
        try:
            await pool.execute("SET search_path = ag_catalog, \"$user\", public")
        except Exception:
            pass
        check = await pool.fetchval(
            "SELECT 1 FROM ag_catalog.ag_graph WHERE name = $1",
            self._graph_name,
        )
        if check is None:
            await pool.execute(
                f"SELECT * FROM ag_catalog.create_graph('{self._graph_name}')"
            )

    async def initialize(self) -> None:
        await self._pool.initialize()
        await self._create_graph()

    async def finalize(self) -> None:
        pass

    @staticmethod
    def _parse_vertex(agtype_json: Any) -> Optional[GraphNode]:
        """Parse AGE vertex JSON to GraphNode."""
        if agtype_json is None:
            return None
        if isinstance(agtype_json, str):
            agtype_json = json.loads(agtype_json)
        props = agtype_json if isinstance(agtype_json, dict) else agtype_json.get("properties", {})
        node_id = props.get("node_id") or props.get("id") or ""
        if isinstance(node_id, dict):
            node_id = str(node_id.get("value", ""))
        return GraphNode(id=str(node_id), properties=dict(props))

    async def has_node(self, node_id: str) -> bool:
        esc = _escape_cypher(node_id)
        rows = await self._cypher_query(
            f"MATCH (n:Node {{node_id: '{esc}'}}) RETURN n LIMIT 1",
            ["n"],
        )
        return len(rows) > 0 and rows[0].get("n") is not None

    async def get_node(self, node_id: str) -> Optional[GraphNode]:
        esc = _escape_cypher(node_id)
        rows = await self._cypher_query(
            f"MATCH (n:Node {{node_id: '{esc}'}}) RETURN n",
            ["n"],
        )
        if not rows or rows[0].get("n") is None:
            return None
        return self._parse_vertex(rows[0]["n"])

    async def upsert_node(self, node_id: str, properties: Dict[str, Any]) -> None:
        esc = _escape_cypher(node_id)
        props = dict(properties)
        props["node_id"] = node_id
        props_cypher = _properties_to_cypher(props)
        await self._cypher_execute(
            f"MERGE (n:Node {{node_id: '{esc}'}}) SET n = {props_cypher}"
        )

    async def delete_node(self, node_id: str) -> None:
        esc = _escape_cypher(node_id)
        await self._cypher_execute(
            f"MATCH (n:Node {{node_id: '{esc}'}}) DETACH DELETE n"
        )

    async def node_degree(self, node_id: str) -> int:
        # Use Cypher count
        esc = _escape_cypher(node_id)
        rows = await self._cypher_query(
            f"MATCH (n:Node {{node_id: '{esc}'}})-[r]-() RETURN count(r) AS c",
            ["c"],
        )
        if not rows:
            return 0
        c = rows[0].get("c")
        if isinstance(c, dict):
            c = c.get("value", 0)
        return int(c) if c is not None else 0

    async def node_degrees_batch(self, node_ids: List[str]) -> List[Tuple[str, int]]:
        return [(nid, await self.node_degree(nid)) for nid in node_ids]

    async def get_all_nodes(self) -> List[GraphNode]:
        rows = await self._cypher_query("MATCH (n:Node) RETURN n", ["n"])
        out = []
        for r in rows:
            node = self._parse_vertex(r.get("n"))
            if node:
                out.append(node)
        return out

    async def get_nodes_by_ids(self, node_ids: List[str]) -> List[GraphNode]:
        if not node_ids:
            return []
        ids_list = ", ".join("'" + _escape_cypher(i) + "'" for i in node_ids)
        rows = await self._cypher_query(
            f"MATCH (n:Node) WHERE n.node_id IN [{ids_list}] RETURN n",
            ["n"],
        )
        return [n for r in rows if (n := self._parse_vertex(r.get("n")))]

    async def get_nodes_batch(self, node_ids: List[str]) -> Dict[str, GraphNode]:
        nodes = await self.get_nodes_by_ids(node_ids)
        return {n.id: n for n in nodes}

    async def get_edges_for_nodes_batch(self, node_ids: List[str]) -> List[GraphEdge]:
        node_set = set(node_ids)
        all_edges = await self.get_all_edges()
        return [
            e for e in all_edges
            if e.source in node_set and e.target in node_set
        ]

    async def has_edge(self, source: str, target: str) -> bool:
        rows = await self._cypher_query(
            f"MATCH (a:Node {{node_id: '{_escape_cypher(source)}'}})-[r]->(b:Node {{node_id: '{_escape_cypher(target)}'}}) RETURN r LIMIT 1",
            ["r"],
        )
        return len(rows) > 0 and rows[0].get("r") is not None

    async def get_edge(self, source: str, target: str) -> Optional[GraphEdge]:
        # AGE edges: we need to match and return properties
        rows = await self._cypher_query(
            f"MATCH (a:Node {{node_id: '{_escape_cypher(source)}'}})-[r]->(b:Node {{node_id: '{_escape_cypher(target)}'}}) RETURN r",
            ["r"],
        )
        if not rows or rows[0].get("r") is None:
            return None
        r = rows[0]["r"]
        if isinstance(r, dict):
            props = r.get("properties", r)
        else:
            props = {}
        return GraphEdge(source=source, target=target, properties=dict(props))

    async def upsert_edge(
        self, source: str, target: str, properties: Dict[str, Any]
    ) -> None:
        sa, ta = _escape_cypher(source), _escape_cypher(target)
        props_cypher = _properties_to_cypher(properties)
        await self._cypher_execute(
            f"MATCH (a:Node {{node_id: '{sa}'}}), (b:Node {{node_id: '{ta}'}}) "
            f"MERGE (a)-[r:REL]->(b) SET r = {props_cypher}"
        )

    async def delete_edge(self, source: str, target: str) -> None:
        sa, ta = _escape_cypher(source), _escape_cypher(target)
        await self._cypher_execute(
            f"MATCH (a:Node {{node_id: '{sa}'}})-[r]->(b:Node {{node_id: '{ta}'}}) DELETE r"
        )

    async def get_node_edges(self, node_id: str) -> List[GraphEdge]:
        esc = _escape_cypher(node_id)
        rows = await self._cypher_query(
            f"MATCH (a:Node {{node_id: '{esc}'}})-[r]-(b:Node) RETURN a, r, b",
            ["a", "r", "b"],
        )
        edges = []
        for r in rows:
            rel = r.get("r") or {}
            a_id = (r.get("a") or {}).get("node_id") or (r.get("a") or {}).get("properties", {}).get("node_id")
            b_id = (r.get("b") or {}).get("node_id") or (r.get("b") or {}).get("properties", {}).get("node_id")
            if isinstance(a_id, dict):
                a_id = a_id.get("value", "")
            if isinstance(b_id, dict):
                b_id = b_id.get("value", "")
            props = rel.get("properties", rel) if isinstance(rel, dict) else {}
            edges.append(GraphEdge(source=str(a_id), target=str(b_id), properties=dict(props)))
        return edges

    async def get_edges_for_node_set(
        self,
        node_ids: List[str],
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[GraphEdge]:
        all_edges = await self.get_all_edges()
        node_set = set(node_ids)
        out = []
        for e in all_edges:
            if e.source not in node_set or e.target not in node_set:
                continue
            if tenant_id and e.properties.get("tenant_id") != tenant_id:
                continue
            if workspace_id and e.properties.get("workspace_id") != workspace_id:
                continue
            out.append(e)
        return out

    async def get_nodes_with_degrees_batch(
        self, node_ids: List[str]
    ) -> List[Tuple[GraphNode, int, int]]:
        nodes = await self.get_nodes_batch(node_ids)
        degs = await self.node_degrees_batch(node_ids)
        deg_map = {nid: d for nid, d in degs}
        return [
            (nodes[nid], deg_map.get(nid, 0), deg_map.get(nid, 0))
            for nid in node_ids
            if nid in nodes
        ]

    async def get_popular_nodes_with_degree(
        self,
        limit: int,
        min_degree: Optional[int] = None,
        entity_type: Optional[str] = None,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[Tuple[GraphNode, int]]:
        labels = await self.get_popular_labels(limit * 2)
        out: List[Tuple[GraphNode, int]] = []
        for nid in labels:
            if len(out) >= limit:
                break
            node = await self.get_node(nid)
            if not node:
                continue
            if entity_type and node.properties.get("entity_type") != entity_type:
                continue
            if tenant_id and node.properties.get("tenant_id") != tenant_id:
                continue
            if workspace_id and node.properties.get("workspace_id") != workspace_id:
                continue
            deg = await self.node_degree(nid)
            if min_degree is not None and deg < min_degree:
                continue
            out.append((node, deg))
        return out[:limit]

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

    async def get_all_edges(self) -> List[GraphEdge]:
        rows = await self._cypher_query(
            "MATCH (a:Node)-[r]->(b:Node) RETURN a, r, b",
            ["a", "r", "b"],
        )
        edges = []
        for r in rows:
            rel = r.get("r") or {}
            a_id = (r.get("a") or {}).get("properties", {}).get("node_id") or (r.get("a") or {}).get("node_id")
            b_id = (r.get("b") or {}).get("properties", {}).get("node_id") or (r.get("b") or {}).get("node_id")
            if isinstance(a_id, dict):
                a_id = a_id.get("value", "")
            if isinstance(b_id, dict):
                b_id = b_id.get("value", "")
            props = rel.get("properties", rel) if isinstance(rel, dict) else {}
            edges.append(GraphEdge(source=str(a_id), target=str(b_id), properties=dict(props)))
        return edges

    async def get_knowledge_graph(
        self, start_node: str, max_depth: int, max_nodes: int
    ) -> KnowledgeGraph:
        visited = {start_node}
        nodes = [await self.get_node(start_node)]
        if not nodes or nodes[0] is None:
            return KnowledgeGraph(nodes=[], edges=[], is_truncated=False)
        nodes = [n for n in nodes if n]
        queue: List[Tuple[str, int]] = [(start_node, 0)]
        while queue and len(nodes) < max_nodes:
            nid, depth = queue.pop(0)
            if depth >= max_depth:
                continue
            for edge in await self.get_node_edges(nid):
                other = edge.target if edge.source == nid else edge.source
                if other not in visited:
                    visited.add(other)
                    n = await self.get_node(other)
                    if n and len(nodes) < max_nodes:
                        nodes.append(n)
                    queue.append((other, depth + 1))
        edges = await self.get_edges_for_nodes_batch(list(visited))
        return KnowledgeGraph(
            nodes=nodes,
            edges=edges,
            is_truncated=len(visited) >= max_nodes,
        )

    async def get_popular_labels(self, limit: int) -> List[str]:
        rows = await self._cypher_query(
            "MATCH (n:Node) WITH n, size((n)--()) AS deg ORDER BY deg DESC LIMIT " + str(limit),
            ["n"],
        )
        out = []
        for r in rows:
            n = self._parse_vertex(r.get("n"))
            if n:
                out.append(n.id)
        return out[:limit]

    async def search_labels(self, query: str, limit: int) -> List[str]:
        all_nodes = await self.get_all_nodes()
        q = (query or "").lower()
        return [n.id for n in all_nodes if q in n.id.lower()][:limit]

    async def search_nodes(
        self,
        query: str,
        limit: int,
        entity_type: Optional[str] = None,
        tenant_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
    ) -> List[Tuple[GraphNode, int]]:
        all_nodes = await self.get_all_nodes()
        q = (query or "").lower()
        out = []
        for n in all_nodes:
            if q not in n.id.lower() and q not in str(n.properties.get("description", "")).lower():
                continue
            if entity_type and n.properties.get("entity_type") != entity_type:
                continue
            if tenant_id and n.properties.get("tenant_id") != tenant_id:
                continue
            if workspace_id and n.properties.get("workspace_id") != workspace_id:
                continue
            deg = await self.node_degree(n.id)
            out.append((n, deg))
        out.sort(key=lambda x: -x[1])
        return out[:limit]

    async def get_neighbors(self, node_id: str, depth: int) -> List[GraphNode]:
        if depth <= 0:
            return []
        kg = await self.get_knowledge_graph(node_id, depth, 10000)
        return [n for n in kg.nodes if n.id != node_id]

    async def node_count(self) -> int:
        rows = await self._cypher_query(
            "MATCH (n:Node) RETURN count(n) AS c",
            ["c"],
        )
        if not rows:
            return 0
        c = rows[0].get("c")
        if isinstance(c, dict):
            c = c.get("value", c)
        return int(c) if c is not None else 0

    async def edge_count(self) -> int:
        rows = await self._cypher_query(
            "MATCH ()-[r]->() RETURN count(r) AS c",
            ["c"],
        )
        if not rows:
            return 0
        c = rows[0].get("c")
        if isinstance(c, dict):
            c = c.get("value", c)
        return int(c) if c is not None else 0

    async def node_count_by_workspace(self, workspace_id: UUID) -> int:
        return await self.node_count()

    async def edge_count_by_workspace(self, workspace_id: UUID) -> int:
        return await self.edge_count()

    async def clear(self) -> None:
        await self._cypher_execute("MATCH (n:Node) DETACH DELETE n")

    async def clear_workspace(self, workspace_id: UUID) -> Tuple[int, int]:
        return (0, 0)
