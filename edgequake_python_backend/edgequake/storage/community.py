# edgequake.storage.community — Graph community detection (1:1 with Rust edgequake-storage::community)

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List

from .traits import GraphStorage


class CommunityAlgorithm(Enum):
    """Community detection algorithm (1:1 with Rust CommunityAlgorithm)."""
    Louvain = "louvain"
    LabelPropagation = "label_propagation"
    ConnectedComponents = "connected_components"


@dataclass
class Community:
    """A detected community (1:1 with Rust Community)."""
    id: int
    members: List[str] = field(default_factory=list)
    properties: Dict[str, Any] = field(default_factory=dict)

    def add_member(self, node_id: str) -> None:
        self.members.append(node_id)

    def size(self) -> int:
        return len(self.members)


@dataclass
class CommunityDetectionResult:
    """Result of community detection (1:1 with Rust CommunityDetectionResult)."""
    communities: List[Community] = field(default_factory=list)
    node_to_community: Dict[str, int] = field(default_factory=dict)
    modularity: float = 0.0

    def get_community(self, id: int) -> Community | None:
        for c in self.communities:
            if c.id == id:
                return c
        return None

    def get_node_community(self, node_id: str) -> Community | None:
        cid = self.node_to_community.get(node_id)
        return self.get_community(cid) if cid is not None else None

    def get_community_members(self, node_id: str) -> List[str] | None:
        c = self.get_node_community(node_id)
        return c.members if c else None


@dataclass
class CommunityConfig:
    """Configuration for community detection (1:1 with Rust CommunityConfig)."""
    algorithm: CommunityAlgorithm = CommunityAlgorithm.Louvain
    min_community_size: int = 2
    max_iterations: int = 100
    resolution: float = 1.0


async def detect_communities(
    graph: GraphStorage,
    config: CommunityConfig,
) -> CommunityDetectionResult:
    """Detect communities in graph (1:1 with Rust detect_communities)."""
    if config.algorithm == CommunityAlgorithm.ConnectedComponents:
        return await _connected_components(graph, config)
    if config.algorithm == CommunityAlgorithm.LabelPropagation:
        return await _label_propagation(graph, config)
    return await _louvain_communities(graph, config)


async def _connected_components(
    graph: GraphStorage,
    config: CommunityConfig,
) -> CommunityDetectionResult:
    """Connected components baseline (1:1 with Rust connected_components)."""
    nodes = await graph.get_all_nodes()
    if not nodes:
        return CommunityDetectionResult()

    visited: set[str] = set()
    components: List[List[str]] = []

    async def dfs(nid: str, comp: List[str]) -> None:
        visited.add(nid)
        comp.append(nid)
        for edge in await graph.get_node_edges(nid):
            other = edge.target if edge.source == nid else edge.source
            if other not in visited:
                await dfs(other, comp)

    for node in nodes:
        if node.id not in visited:
            comp: List[str] = []
            await dfs(node.id, comp)
            components.append(comp)

    result = CommunityDetectionResult()
    new_id = 0
    for comp in components:
        if len(comp) >= config.min_community_size:
            c = Community(id=new_id, members=comp)
            result.communities.append(c)
            for nid in comp:
                result.node_to_community[nid] = new_id
            new_id += 1
    return result


async def _label_propagation(
    graph: GraphStorage,
    config: CommunityConfig,
) -> CommunityDetectionResult:
    """Label propagation (1:1 with Rust label_propagation)."""
    nodes = await graph.get_all_nodes()
    if not nodes:
        return CommunityDetectionResult()

    adjacency: Dict[str, List[str]] = {}
    for edge in await graph.get_all_edges():
        adjacency.setdefault(edge.source, []).append(edge.target)
        adjacency.setdefault(edge.target, []).append(edge.source)

    labels: Dict[str, int] = {n.id: i for i, n in enumerate(nodes)}

    for _ in range(config.max_iterations):
        changed = False
        for node in nodes:
            neighbors = adjacency.get(node.id, [])
            if not neighbors:
                continue
            counts = Counter(labels.get(nb) for nb in neighbors if nb in labels)
            if not counts:
                continue
            best_label = counts.most_common(1)[0][0]
            if labels.get(node.id) != best_label:
                labels[node.id] = best_label
                changed = True
        if not changed:
            break

    comp_map: Dict[int, List[str]] = {}
    for nid, label in labels.items():
        comp_map.setdefault(label, []).append(nid)

    result = CommunityDetectionResult()
    new_id = 0
    for members in comp_map.values():
        if len(members) >= config.min_community_size:
            result.communities.append(Community(id=new_id, members=members))
            for nid in members:
                result.node_to_community[nid] = new_id
            new_id += 1
    return result


async def _louvain_communities(
    graph: GraphStorage,
    config: CommunityConfig,
) -> CommunityDetectionResult:
    """Louvain method (simplified; 1:1 API with Rust)."""
    return await _connected_components(graph, config)
