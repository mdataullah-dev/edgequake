# Lineage endpoints (1:1 with Rust handlers/lineage: entity lineage, document lineage)

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from edgequake.auth import AuthContext, get_optional_auth

router = APIRouter(prefix="/lineage", tags=["Lineage"])


class SourceDocumentInfo(BaseModel):
    document_id: str
    chunk_ids: List[str]
    line_ranges: List[Dict[str, Any]]


class DescriptionVersionResponse(BaseModel):
    version: int
    description: str
    source_chunk_id: Optional[str] = None
    created_at: str


class EntityLineageResponse(BaseModel):
    entity_name: str
    entity_type: Optional[str] = None
    source_documents: List[SourceDocumentInfo]
    source_count: int
    description_versions: List[DescriptionVersionResponse]


class EntitySummaryResponse(BaseModel):
    name: str
    entity_type: str
    source_chunks: List[str]
    is_shared: bool


class RelationshipSummaryResponse(BaseModel):
    source: str
    target: str
    relationship_type: str
    source_chunks: List[str]


class ExtractionStatsResponse(BaseModel):
    total_entities: int = 0
    total_relationships: int = 0
    chunk_count: int = 0


class DocumentGraphLineageResponse(BaseModel):
    document_id: str
    chunk_count: int
    entities: List[EntitySummaryResponse]
    relationships: List[RelationshipSummaryResponse]
    extraction_stats: ExtractionStatsResponse


@router.get("/entities/{entity_name}", response_model=EntityLineageResponse)
async def get_entity_lineage(
    request: Request,
    entity_name: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> EntityLineageResponse:
    """GET /lineage/entities/{entity_name} — 1:1 with Rust get_entity_lineage."""
    state = request.app.state
    normalized = entity_name.strip().upper().replace(" ", "_")
    node = await state.graph_storage.get_node(normalized)
    if not node:
        raise HTTPException(status_code=404, detail=f"Entity '{entity_name}' not found")
    source_id = node.properties.get("source_id") or ""
    sources = [s.strip() for s in source_id.split("|") if s.strip()]
    doc_map: Dict[str, List[str]] = {}
    for s in sources:
        if "-chunk-" in s:
            doc_id = s.split("-chunk-")[0]
            doc_map.setdefault(doc_id, []).append(s)
        elif s:
            doc_map.setdefault(s, [])
    source_docs = [SourceDocumentInfo(document_id=d, chunk_ids=chunks, line_ranges=[]) for d, chunks in doc_map.items()]
    entity_type = node.properties.get("entity_type")
    return EntityLineageResponse(
        entity_name=normalized,
        entity_type=entity_type,
        source_documents=source_docs,
        source_count=len(source_docs),
        description_versions=[DescriptionVersionResponse(version=1, description=node.properties.get("description", ""), created_at="")],
    )


@router.get("/documents/{document_id}", response_model=DocumentGraphLineageResponse)
async def get_document_lineage(
    request: Request,
    document_id: str,
    auth: AuthContext = Depends(get_optional_auth),
) -> DocumentGraphLineageResponse:
    """GET /lineage/documents/{document_id} — 1:1 with Rust get_document_lineage."""
    state = request.app.state
    keys = await state.kv_storage.keys()
    chunk_prefix = f"{document_id}-chunk-"
    chunk_ids = [k for k in keys if isinstance(k, str) and k.startswith(chunk_prefix)]
    meta_key = f"doc:{document_id}"
    if not chunk_ids and meta_key not in keys:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found")
    all_nodes = await state.graph_storage.get_all_nodes()
    entities: List[EntitySummaryResponse] = []
    for node in all_nodes:
        source_id = node.properties.get("source_id") or ""
        sources = [s for s in source_id.split("|") if s.strip()]
        doc_sources = [s for s in sources if s.startswith(chunk_prefix) or s == document_id]
        if not doc_sources:
            continue
        entity_type = node.properties.get("entity_type", "unknown")
        is_shared = len(sources) > len(doc_sources)
        entities.append(
            EntitySummaryResponse(name=node.id, entity_type=entity_type, source_chunks=doc_sources, is_shared=is_shared)
        )
    all_edges = await state.graph_storage.get_all_edges()
    entity_ids = {e.name for e in entities}
    relationships: List[RelationshipSummaryResponse] = []
    for e in all_edges:
        if e.source in entity_ids and e.target in entity_ids:
            relationships.append(
                RelationshipSummaryResponse(
                    source=e.source,
                    target=e.target,
                    relationship_type=e.properties.get("relation_type", "RELATED_TO"),
                    source_chunks=[],
                )
            )
    return DocumentGraphLineageResponse(
        document_id=document_id,
        chunk_count=len(chunk_ids),
        entities=entities,
        relationships=relationships,
        extraction_stats=ExtractionStatsResponse(total_entities=len(entities), total_relationships=len(relationships), chunk_count=len(chunk_ids)),
    )
