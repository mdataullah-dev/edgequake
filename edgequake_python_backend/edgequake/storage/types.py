# edgequake.storage.types — Graph and vector types (1:1 with Rust storage traits)

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

# VectorSearchResult (Rust VectorSearchResult)
@dataclass
class VectorSearchResult:
    id: str
    score: float
    metadata: Dict[str, Any] = field(default_factory=dict)


# GraphNode (Rust GraphNode)
@dataclass
class GraphNode:
    id: str
    properties: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def new(cls, id: str) -> "GraphNode":
        return cls(id=id)

    @classmethod
    def with_properties(cls, id: str, properties: Dict[str, Any]) -> "GraphNode":
        return cls(id=id, properties=dict(properties))

    def set_property(self, key: str, value: Any) -> None:
        self.properties[key] = value

    def get_property(self, key: str) -> Any:
        return self.properties.get(key)


# GraphEdge (Rust GraphEdge)
@dataclass
class GraphEdge:
    source: str
    target: str
    properties: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def new(cls, source: str, target: str) -> "GraphEdge":
        return cls(source=source, target=target)

    @classmethod
    def with_properties(
        cls, source: str, target: str, properties: Dict[str, Any]
    ) -> "GraphEdge":
        return cls(source=source, target=target, properties=dict(properties))

    def set_property(self, key: str, value: Any) -> None:
        self.properties[key] = value

    def get_property(self, key: str) -> Any:
        return self.properties.get(key)


# KnowledgeGraph (Rust KnowledgeGraph)
@dataclass
class KnowledgeGraph:
    nodes: List[GraphNode] = field(default_factory=list)
    edges: List[GraphEdge] = field(default_factory=list)
    is_truncated: bool = False

    def node_count(self) -> int:
        return len(self.nodes)

    def edge_count(self) -> int:
        return len(self.edges)

    def is_empty(self) -> bool:
        return len(self.nodes) == 0 and len(self.edges) == 0

    def add_node(self, node: GraphNode) -> None:
        self.nodes.append(node)

    def add_edge(self, edge: GraphEdge) -> None:
        self.edges.append(edge)
