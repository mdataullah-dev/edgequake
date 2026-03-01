# Graph endpoints (1:1 with Rust handlers/graph)

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from edgequake.auth import AuthContext, get_optional_auth

router = APIRouter(prefix="/graph", tags=["Graph"])

# --- DTOs (match Rust graph_types) ---


class GraphNodeResponse(BaseModel):
    id: str
    label: str
    node_type: str
    description: str
    degree: int
    properties: Dict[str, Any]


class GraphEdgeResponse(BaseModel):
    source: str
    target: str
    edge_type: str
    weight: float
    properties: Dict[str, Any]


class SearchLabelsResponse(BaseModel):
    labels: List[str]


class PopularLabel(BaseModel):
    label: str
    entity_type: str
    degree: int
    description: str


class PopularLabelsResponse(BaseModel):
    labels: List[PopularLabel]
    total_entities: int


class NodeDegree(BaseModel):
    node_id: str
    degree: int


class BatchDegreeRequest(BaseModel):
    node_ids: List[str]


class BatchDegreeResponse(BaseModel):
    degrees: List[NodeDegree]
    count: int


def _node_to_response(node: Any, degree: int) -> GraphNodeResponse:
    nid = node.id if hasattr(node, "id") else str(node.get("id", ""))
    props = getattr(node, "properties", {}) if hasattr(node, "properties") else (node if isinstance(node, dict) else {})
    if not isinstance(props, dict):
        props = {}
    return GraphNodeResponse(
        id=nid,
        label=nid,
        node_type=props.get("entity_type", "UNKNOWN"),
        description=props.get("description", ""),
        degree=degree,
        properties=props,
    )


@router.get("")
async def get_graph(
    request: Request,
    start_node: Optional[str] = Query(None),
    depth: int = Query(2, ge=1, le=5),
    max_nodes: int = Query(100, ge=1, le=1000),
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """Get knowledge graph (1:1 with Rust get_graph)."""
    state = request.app.state
    total_nodes = await state.graph_storage.node_count()
    total_edges = await state.graph_storage.edge_count()
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    if start_node:
        kg = await state.graph_storage.get_knowledge_graph(start_node, depth, max_nodes)
        nodes = [{"id": n.id, "label": n.properties.get("label", n.id), "properties": n.properties} for n in kg.nodes]
        edges = [{"source": e.source, "target": e.target, "properties": e.properties} for e in kg.edges]
    else:
        all_nodes = await state.graph_storage.get_all_nodes()
        nodes = [{"id": n.id, "label": n.properties.get("label", n.id), "properties": n.properties} for n in all_nodes[:max_nodes]]
        all_edges = await state.graph_storage.get_all_edges()
        edges = [{"source": e.source, "target": e.target, "properties": e.properties} for e in all_edges[:max_nodes * 2]]
    return {
        "nodes": nodes,
        "edges": edges,
        "is_truncated": total_nodes > max_nodes or total_edges > max_nodes * 2,
        "total_nodes": total_nodes,
        "total_edges": total_edges,
    }


@router.get("/stats")
async def get_graph_stats(
    request: Request,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """Get graph statistics (1:1 with Rust get_graph_stats)."""
    state = request.app.state
    return {
        "node_count": await state.graph_storage.node_count(),
        "edge_count": await state.graph_storage.edge_count(),
    }


@router.get("/stream")
async def stream_graph(
    request: Request,
    max_nodes: int = Query(100, ge=1, le=500),
    batch_size: int = Query(50, ge=1, le=200),
    auth: AuthContext = Depends(get_optional_auth),
):
    """GET /graph/stream — SSE stream of graph (1:1 with Rust stream_graph)."""
    state = request.app.state

    async def generate():
        total_nodes = await state.graph_storage.node_count()
        total_edges = await state.graph_storage.edge_count()
        yield f"data: {json.dumps({'event': 'metadata', 'total_nodes': total_nodes, 'total_edges': total_edges})}\n\n"
        all_nodes = await state.graph_storage.get_all_nodes()
        for i in range(0, min(len(all_nodes), max_nodes), batch_size):
            batch = all_nodes[i : i + batch_size]
            degs = await state.graph_storage.node_degrees_batch([n.id for n in batch])
            deg_map = dict(degs)
            nodes_data = [
                {"id": n.id, "label": n.id, "node_type": n.properties.get("entity_type", "UNKNOWN"), "description": n.properties.get("description", ""), "degree": deg_map.get(n.id, 0), "properties": n.properties}
                for n in batch
            ]
            yield f"data: {json.dumps({'event': 'nodes', 'nodes': nodes_data})}\n\n"
        all_edges = await state.graph_storage.get_all_edges()
        edges_data = [{"source": e.source, "target": e.target, "edge_type": e.properties.get("relation_type", "RELATED_TO"), "weight": float(e.properties.get("weight", 1))} for e in all_edges[: max_nodes * 2]]
        yield f"data: {json.dumps({'event': 'edges', 'edges': edges_data})}\n\n"
        yield f"data: {json.dumps({'event': 'done'})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/nodes/{node_id}", response_model=GraphNodeResponse)
async def get_node(
    request: Request,
    node_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> GraphNodeResponse:
    """GET /graph/nodes/{node_id} — 1:1 with Rust get_node."""
    state = request.app.state
    node = await state.graph_storage.get_node(node_id)
    if not node:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Node '{node_id}' not found")
    degree = await state.graph_storage.node_degree(node_id)
    return _node_to_response(node, degree)


@router.get("/nodes/search")
async def search_nodes(
    request: Request,
    q: str = Query(..., description="Search query"),
    limit: int = Query(50, ge=1, le=200),
    include_neighbors: bool = False,
    neighbor_depth: int = 1,
    entity_type: Optional[str] = None,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """GET /graph/nodes/search — 1:1 with Rust search_nodes."""
    state = request.app.state
    tenant_id = getattr(auth, "tenant_id", None) if auth else None
    workspace_id = getattr(auth, "workspace_id", None) if auth else None
    matching = await state.graph_storage.search_nodes(q, limit, entity_type, tenant_id, workspace_id)
    node_ids = [n.id for n, _ in matching]
    edges: List[GraphEdgeResponse] = []
    if len(matching) > 1 and hasattr(state.graph_storage, "get_edges_for_nodes_batch"):
        edge_list = await state.graph_storage.get_edges_for_nodes_batch(node_ids)
        edges = [
            GraphEdgeResponse(
                source=e.source,
                target=e.target,
                edge_type=e.properties.get("relation_type", "RELATED_TO"),
                weight=float(e.properties.get("weight", 1)),
                properties=e.properties,
            )
            for e in edge_list
        ]
    nodes = [_node_to_response(n, d) for n, d in matching]
    return {
        "nodes": [n.model_dump() for n in nodes],
        "edges": [e.model_dump() for e in edges],
        "total_matches": len(nodes),
        "is_truncated": len(nodes) >= limit,
    }


@router.get("/labels/search", response_model=SearchLabelsResponse)
async def search_labels(
    request: Request,
    q: str = Query(..., description="Search query"),
    limit: int = Query(20, ge=1, le=100),
    auth: AuthContext = Depends(get_optional_auth),
) -> SearchLabelsResponse:
    """GET /graph/labels/search — 1:1 with Rust search_labels."""
    state = request.app.state
    labels = await state.graph_storage.search_labels(q, limit)
    return SearchLabelsResponse(labels=labels)


@router.get("/labels/popular", response_model=PopularLabelsResponse)
async def get_popular_labels(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    min_degree: Optional[int] = None,
    entity_type: Optional[str] = None,
    auth: AuthContext = Depends(get_optional_auth),
) -> PopularLabelsResponse:
    """GET /graph/labels/popular — 1:1 with Rust get_popular_labels."""
    state = request.app.state
    total = await state.graph_storage.node_count()
    label_ids = await state.graph_storage.get_popular_labels(limit)
    out: List[PopularLabel] = []
    for nid in label_ids:
        node = await state.graph_storage.get_node(nid)
        if not node:
            continue
        degree = await state.graph_storage.node_degree(nid)
        if min_degree is not None and degree < min_degree:
            continue
        if entity_type and node.properties.get("entity_type") != entity_type:
            continue
        out.append(
            PopularLabel(
                label=nid,
                entity_type=node.properties.get("entity_type", "UNKNOWN"),
                degree=degree,
                description=node.properties.get("description", ""),
            )
        )
    return PopularLabelsResponse(labels=out, total_entities=total)


@router.post("/degrees/batch", response_model=BatchDegreeResponse)
async def get_degrees_batch(
    request: Request,
    body: BatchDegreeRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> BatchDegreeResponse:
    """POST /graph/degrees/batch — 1:1 with Rust get_degrees_batch."""
    if not body.node_ids:
        return BatchDegreeResponse(degrees=[], count=0)
    state = request.app.state
    result = await state.graph_storage.node_degrees_batch(body.node_ids)
    degrees = [NodeDegree(node_id=nid, degree=d) for nid, d in result]
    return BatchDegreeResponse(degrees=degrees, count=len(degrees))


# --- Entities (1:1 with Rust handlers/entities) ---

def _normalize_entity_name(name: str) -> str:
    return name.strip().upper().replace(" ", "_") if name else ""


class CreateEntityRequest(BaseModel):
    entity_name: str
    entity_type: str
    description: str
    source_id: str = "manual_entry"
    metadata: Optional[Dict[str, Any]] = None


class UpdateEntityRequest(BaseModel):
    entity_type: Optional[str] = None
    description: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class MergeEntitiesRequest(BaseModel):
    source_entity: str
    target_entity: str
    merge_strategy: str = "prefer_target"
    metadata: Optional[Dict[str, Any]] = None


@router.get("/entities")
async def list_entities(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    entity_type: Optional[str] = None,
    search: Optional[str] = None,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """GET /graph/entities — 1:1 with Rust list_entities."""
    state = request.app.state
    all_nodes = await state.graph_storage.get_all_nodes()
    items = []
    for n in all_nodes:
        if entity_type and n.properties.get("entity_type") != entity_type:
            continue
        if search and search.lower() not in n.id.lower() and search.lower() not in str(n.properties.get("description", "")).lower():
            continue
        degree = await state.graph_storage.node_degree(n.id)
        items.append(_node_to_response(n, degree))
    total = len(items)
    start = (page - 1) * page_size
    page_items = items[start : start + page_size]
    return {"entities": [p.model_dump() for p in page_items], "total": total, "page": page, "page_size": page_size, "total_pages": (total + page_size - 1) // page_size if total else 0}


@router.post("/entities")
async def create_entity(
    request: Request,
    body: CreateEntityRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """POST /graph/entities — 1:1 with Rust create_entity."""
    state = request.app.state
    name = _normalize_entity_name(body.entity_name)
    if not name:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="Entity name required")
    props = {"entity_type": body.entity_type, "description": body.description, "source_id": body.source_id, **(body.metadata or {})}
    await state.graph_storage.upsert_node(name, props)
    degree = await state.graph_storage.node_degree(name)
    return _node_to_response(SimpleNamespace(id=name, properties=props), degree).model_dump()


@router.get("/entities/exists")
async def entity_exists(
    request: Request,
    entity_name: str = Query(..., alias="entity_name"),
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, bool]:
    """GET /graph/entities/exists — 1:1 with Rust entity_exists."""
    state = request.app.state
    name = _normalize_entity_name(entity_name)
    node = await state.graph_storage.get_node(name)
    return {"exists": node is not None}


@router.post("/entities/merge")
async def merge_entities(
    request: Request,
    body: MergeEntitiesRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """POST /graph/entities/merge — 1:1 with Rust merge_entities."""
    state = request.app.state
    source = _normalize_entity_name(body.source_entity)
    target = _normalize_entity_name(body.target_entity)
    target_node = await state.graph_storage.get_node(target)
    if not target_node:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Target entity '{target}' not found")
    source_node = await state.graph_storage.get_node(source)
    if not source_node:
        raise HTTPException(status_code=404, detail=f"Source entity '{source}' not found")
    merged_props = {**target_node.properties}
    if body.merge_strategy == "prefer_source":
        merged_props.update(source_node.properties)
    elif body.merge_strategy == "merge":
        merged_props.update(source_node.properties)
    await state.graph_storage.upsert_node(target, merged_props)
    await state.graph_storage.delete_node(source)
    degree = await state.graph_storage.node_degree(target)
    return _node_to_response(SimpleNamespace(id=target, properties=merged_props), degree).model_dump()


@router.get("/entities/{entity_name}")
async def get_entity(
    request: Request,
    entity_name: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> GraphNodeResponse:
    """GET /graph/entities/{entity_name} — 1:1 with Rust get_entity."""
    state = request.app.state
    name = _normalize_entity_name(entity_name)
    node = await state.graph_storage.get_node(name)
    if not node:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Entity '{entity_name}' not found")
    degree = await state.graph_storage.node_degree(name)
    return _node_to_response(node, degree)


@router.put("/entities/{entity_name}")
async def update_entity(
    request: Request,
    entity_name: str,
    body: UpdateEntityRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> GraphNodeResponse:
    """PUT /graph/entities/{entity_name} — 1:1 with Rust update_entity."""
    state = request.app.state
    name = _normalize_entity_name(entity_name)
    node = await state.graph_storage.get_node(name)
    if not node:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Entity '{entity_name}' not found")
    props = dict(node.properties)
    if body.entity_type is not None:
        props["entity_type"] = body.entity_type
    if body.description is not None:
        props["description"] = body.description
    if body.metadata is not None:
        props.update(body.metadata)
    await state.graph_storage.upsert_node(name, props)
    degree = await state.graph_storage.node_degree(name)
    return _node_to_response(SimpleNamespace(id=name, properties=props), degree)


@router.delete("/entities/{entity_name}", status_code=204)
async def delete_entity(
    request: Request,
    entity_name: str,
    auth: AuthContext = Depends(get_optional_auth),
    delete_relationships: bool = True,
    confirm: bool = False,
) -> None:
    """DELETE /graph/entities/{entity_name} — 1:1 with Rust delete_entity."""
    if not confirm:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="confirm=true required")
    state = request.app.state
    name = _normalize_entity_name(entity_name)
    node = await state.graph_storage.get_node(name)
    if not node:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Entity '{entity_name}' not found")
    await state.graph_storage.delete_node(name)


@router.get("/entities/{entity_name}/neighborhood")
async def get_entity_neighborhood(
    request: Request,
    entity_name: str,
    depth: int = Query(1, ge=1, le=3),
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """GET /graph/entities/{entity_name}/neighborhood — 1:1 with Rust get_entity_neighborhood."""
    state = request.app.state
    name = _normalize_entity_name(entity_name)
    node = await state.graph_storage.get_node(name)
    if not node:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Entity '{entity_name}' not found")
    neighbors = await state.graph_storage.get_neighbors(name, depth)
    nodes = [_node_to_response(n, await state.graph_storage.node_degree(n.id)) for n in neighbors]
    node_edges = await state.graph_storage.get_node_edges(name)
    edges = [GraphEdgeResponse(source=e.source, target=e.target, edge_type=e.properties.get("relation_type", "RELATED_TO"), weight=float(e.properties.get("weight", 1)), properties=e.properties) for e in node_edges]
    return {"entity": _node_to_response(node, await state.graph_storage.node_degree(name)).model_dump(), "neighbors": [n.model_dump() for n in nodes], "edges": [e.model_dump() for e in edges]}


# --- Relationships (1:1 with Rust handlers/relationships) ---

class CreateRelationshipRequest(BaseModel):
    source_entity: str
    target_entity: str
    relationship_type: str = "RELATED_TO"
    weight: float = 1.0
    properties: Optional[Dict[str, Any]] = None


class UpdateRelationshipRequest(BaseModel):
    relationship_type: Optional[str] = None
    weight: Optional[float] = None
    properties: Optional[Dict[str, Any]] = None


def _rel_id(source: str, target: str) -> str:
    return f"{min(source, target)}|{max(source, target)}"


@router.get("/relationships")
async def list_relationships(
    request: Request,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """GET /graph/relationships — 1:1 with Rust list_relationships."""
    state = request.app.state
    all_edges = await state.graph_storage.get_all_edges()
    items = [{"relationship_id": _rel_id(e.source, e.target), "source": e.source, "target": e.target, "relationship_type": e.properties.get("relation_type", "RELATED_TO"), "weight": e.properties.get("weight", 1), "properties": e.properties} for e in all_edges]
    return {"relationships": items, "total": len(items)}


@router.post("/relationships")
async def create_relationship(
    request: Request,
    body: CreateRelationshipRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """POST /graph/relationships — 1:1 with Rust create_relationship."""
    state = request.app.state
    src = _normalize_entity_name(body.source_entity)
    tgt = _normalize_entity_name(body.target_entity)
    props = {"relation_type": body.relationship_type, "weight": body.weight, **(body.properties or {})}
    await state.graph_storage.upsert_edge(src, tgt, props)
    return {"relationship_id": _rel_id(src, tgt), "source": src, "target": tgt, "relationship_type": body.relationship_type, "weight": body.weight}


@router.get("/relationships/{relationship_id}")
async def get_relationship(
    request: Request,
    relationship_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """GET /graph/relationships/{relationship_id} — relationship_id format: source|target."""
    state = request.app.state
    parts = relationship_id.split("|")
    if len(parts) != 2:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="relationship_id must be source|target")
    source, target = parts[0], parts[1]
    edge = await state.graph_storage.get_edge(source, target)
    if not edge:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Relationship not found")
    return {"relationship_id": relationship_id, "source": edge.source, "target": edge.target, "relationship_type": edge.properties.get("relation_type", "RELATED_TO"), "weight": edge.properties.get("weight", 1), "properties": edge.properties}


@router.put("/relationships/{relationship_id}")
async def update_relationship(
    request: Request,
    relationship_id: str,
    body: UpdateRelationshipRequest,
    auth: AuthContext = Depends(get_optional_auth),
) -> Dict[str, Any]:
    """PUT /graph/relationships/{relationship_id} — 1:1 with Rust update_relationship."""
    state = request.app.state
    parts = relationship_id.split("|")
    if len(parts) != 2:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="relationship_id must be source|target")
    source, target = parts[0], parts[1]
    edge = await state.graph_storage.get_edge(source, target)
    if not edge:
        raise HTTPException(status_code=404, detail="Relationship not found")
    props = dict(edge.properties)
    if body.relationship_type is not None:
        props["relation_type"] = body.relationship_type
    if body.weight is not None:
        props["weight"] = body.weight
    if body.properties:
        props.update(body.properties)
    await state.graph_storage.upsert_edge(source, target, props)
    return {"relationship_id": relationship_id, "source": source, "target": target, "relationship_type": props.get("relation_type", "RELATED_TO"), "weight": props.get("weight", 1)}


@router.delete("/relationships/{relationship_id}", status_code=204)
async def delete_relationship(
    request: Request,
    relationship_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> None:
    """DELETE /graph/relationships/{relationship_id} — 1:1 with Rust delete_relationship."""
    state = request.app.state
    parts = relationship_id.split("|")
    if len(parts) != 2:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="relationship_id must be source|target")
    source, target = parts[0], parts[1]
    edge = await state.graph_storage.get_edge(source, target)
    if not edge:
        raise HTTPException(status_code=404, detail="Relationship not found")
    await state.graph_storage.delete_edge(source, target)
