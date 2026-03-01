# edgequake.storage.pdf_storage — PDF document storage (1:1 with Rust edgequake-storage::pdf_storage)

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable
from uuid import UUID

from .error import InvalidData, StorageError


class PdfProcessingStatus(str, Enum):
    """PDF processing status (1:1 with Rust PdfProcessingStatus)."""
    Pending = "pending"
    Processing = "processing"
    Completed = "completed"
    Failed = "failed"


class ExtractionMethod(str, Enum):
    """PDF extraction method (1:1 with Rust ExtractionMethod)."""
    Text = "text"
    Vision = "vision"
    Hybrid = "hybrid"


@dataclass
class PdfDocument:
    """PDF document in storage (1:1 with Rust PdfDocument)."""
    pdf_id: UUID
    workspace_id: UUID
    document_id: Optional[UUID] = None
    filename: str = ""
    content_type: str = "application/pdf"
    file_size_bytes: int = 0
    sha256_checksum: str = ""
    page_count: Optional[int] = None
    pdf_data: bytes = field(default_factory=bytes)
    processing_status: PdfProcessingStatus = PdfProcessingStatus.Pending
    extraction_method: Optional[ExtractionMethod] = None
    vision_model: Optional[str] = None
    markdown_content: Optional[str] = None
    extraction_errors: Optional[Dict[str, Any]] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    processed_at: Optional[datetime] = None
    updated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class CreatePdfRequest:
    """Request to create a PDF (1:1 with Rust CreatePdfRequest)."""
    workspace_id: UUID
    filename: str
    content_type: str
    file_size_bytes: int
    sha256_checksum: str
    page_count: Optional[int] = None
    pdf_data: bytes = field(default_factory=bytes)
    vision_model: Optional[str] = None


@dataclass
class UpdatePdfProcessingRequest:
    """Request to update PDF processing (1:1 with Rust UpdatePdfProcessingRequest)."""
    pdf_id: UUID
    processing_status: PdfProcessingStatus
    extraction_method: Optional[ExtractionMethod] = None
    markdown_content: Optional[str] = None
    extraction_errors: Optional[Dict[str, Any]] = None
    document_id: Optional[UUID] = None
    vision_model: Optional[str] = None


@dataclass
class ListPdfFilter:
    """Filter for listing PDFs (1:1 with Rust ListPdfFilter)."""
    workspace_id: Optional[UUID] = None
    processing_status: Optional[PdfProcessingStatus] = None
    page: Optional[int] = None
    page_size: Optional[int] = None


@dataclass
class PdfList:
    """PDF list response (1:1 with Rust PdfList)."""
    items: List[PdfDocument] = field(default_factory=list)
    total_count: int = 0
    page: int = 1
    page_size: int = 20


def calculate_pdf_checksum(data: bytes) -> str:
    """SHA-256 checksum of PDF data (1:1 with Rust calculate_pdf_checksum)."""
    return hashlib.sha256(data).hexdigest()


def validate_pdf_data(data: bytes) -> None:
    """Validate PDF format (1:1 with Rust validate_pdf_data). Raises StorageError if invalid."""
    if not data:
        raise InvalidData("PDF data is empty")
    if len(data) > 104_857_600:
        raise InvalidData(f"PDF size {len(data)} exceeds 100MB limit")
    if not data.startswith(b"%PDF-"):
        raise InvalidData("Invalid PDF format (missing %PDF- signature)")


@runtime_checkable
class PdfDocumentStorage(Protocol):
    """Trait for PDF document storage (1:1 with Rust PdfDocumentStorage)."""

    async def create_pdf(self, request: CreatePdfRequest) -> UUID: ...

    async def get_pdf(self, pdf_id: UUID) -> Optional[PdfDocument]: ...

    async def find_pdf_by_checksum(
        self, workspace_id: UUID, checksum: str
    ) -> Optional[PdfDocument]: ...

    async def update_pdf_status(
        self, pdf_id: UUID, status: PdfProcessingStatus
    ) -> None: ...

    async def update_pdf_processing(
        self, request: UpdatePdfProcessingRequest
    ) -> None: ...

    async def link_pdf_to_document(
        self, pdf_id: UUID, document_id: UUID
    ) -> None: ...

    async def list_pdfs(self, filter: ListPdfFilter) -> PdfList: ...

    async def delete_pdf(self, pdf_id: UUID) -> None: ...

    async def count_pdfs(
        self,
        workspace_id: UUID,
        status: Optional[PdfProcessingStatus] = None,
    ) -> int: ...
