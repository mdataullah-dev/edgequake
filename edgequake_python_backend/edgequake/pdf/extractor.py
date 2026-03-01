# edgequake.pdf.extractor — PDF to Markdown extraction (1:1 with Rust PdfExtractor)
#
# Rust processor chain order (for parity reference; not run in Python):
# SpacedTextProcessor → MarginFilterProcessor → GarbledTextFilterProcessor → LayoutProcessor
# → HeadingBodySplitProcessor → ListDetectionProcessor → SectionNumberMergeProcessor
# → StyleDetectionProcessor → HeaderDetectionProcessor → SectionPatternProcessor
# → CaptionDetectionProcessor → CodeBlockDetectionProcessor → HyphenContinuationProcessor
# → BlockMergeProcessor → PostProcessor. TableDetectionProcessor/TextTableReconstructionProcessor
# are disabled in Rust (OODA-IT42). Python uses pypdfium2 text-only extraction.

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

from .config import PdfConfig
from .error import PageError, PdfError


@dataclass
class ExtractedImage:
    """Extracted image with metadata (1:1 with Rust ExtractedImage)."""
    id: str
    mime_type: str
    page: int
    index: int
    description: Optional[str] = None
    dimensions: Optional[tuple[int, int]] = None


@dataclass
class DocumentMetadata:
    """Document metadata (1:1 with Rust DocumentMetadata)."""
    title: Optional[str] = None
    author: Optional[str] = None
    subject: Optional[str] = None
    keywords: List[str] = field(default_factory=list)
    creator: Optional[str] = None
    producer: Optional[str] = None
    creation_date: Optional[str] = None
    modification_date: Optional[str] = None
    pdf_version: Optional[str] = None
    encrypted: bool = False
    linearized: bool = False
    language: Optional[str] = None


@dataclass
class PdfInfo:
    """Basic PDF information (1:1 with Rust PdfInfo)."""
    page_count: int
    pdf_version: str
    has_images: bool
    image_count: int
    file_size: int


@dataclass
class PageContent:
    """Page content extracted from PDF (1:1 with Rust PageContent)."""

    page_number: int
    text: str
    markdown: str
    images: List[ExtractedImage] = field(default_factory=list)


@dataclass
class ExtractionResult:
    """Result of full document extraction (1:1 with Rust ExtractionResult)."""

    page_count: int
    markdown: str
    pages: List[PageContent]
    images: List[ExtractedImage]
    metadata: DocumentMetadata
    page_errors: List[PageError]

    def is_complete(self) -> bool:
        return len(self.page_errors) == 0

    def failed_page_count(self) -> int:
        return len(self.page_errors)

    def success_rate(self) -> float:
        if self.page_count == 0:
            return 100.0
        return 100.0 * (self.page_count - len(self.page_errors)) / self.page_count

    def status_summary(self) -> str:
        if self.is_complete():
            return f"Extracted {self.page_count} pages successfully"
        return (
            f"Extracted {len(self.pages)}/{self.page_count} pages "
            f"({self.success_rate():.1f}% success), {len(self.page_errors)} failures"
        )


@runtime_checkable
class ProgressCallback(Protocol):
    """Callback for PDF extraction progress (1:1 with Rust ProgressCallback)."""

    def on_extraction_start(self, total_pages: int) -> None: ...
    def on_page_start(self, page_num: int, total_pages: int) -> None: ...
    def on_page_complete(self, page_num: int, markdown_len: int) -> None: ...
    def on_page_error(self, page_num: int, error: str) -> None: ...
    def on_extraction_complete(self, total_pages: int, success_count: int) -> None: ...
    def on_progress(self, phase: str, percent: float) -> None: ...


class NoopProgress:
    """No-op progress callback (1:1 with Rust NoopProgress)."""
    def on_extraction_start(self, total_pages: int) -> None: pass
    def on_page_start(self, page_num: int, total_pages: int) -> None: pass
    def on_page_complete(self, page_num: int, markdown_len: int) -> None: pass
    def on_page_error(self, page_num: int, error: str) -> None: pass
    def on_extraction_complete(self, total_pages: int, success_count: int) -> None: pass
    def on_progress(self, phase: str, percent: float) -> None: pass


class PdfExtractor:
    """PDF to Markdown extractor (1:1 with Rust PdfExtractor). Uses pypdfium2 for text."""

    def __init__(
        self,
        llm_provider: Optional[Any] = None,
        config: Optional[PdfConfig] = None,
    ):
        self._llm = llm_provider
        self.config = config or PdfConfig()

    def get_info(self, pdf_bytes: bytes) -> PdfInfo:
        """Get PDF metadata without full extraction (1:1 with Rust get_info)."""
        try:
            import pypdfium2 as pdfium
        except ImportError as e:
            raise PdfError("pypdfium2 not installed") from e
        try:
            pdf = pdfium.PdfDocument(pdf_bytes, autoclose=False)
            page_count = len(pdf)
            pdf_version = "1.7"
            if hasattr(pdf, "get_version"):
                v = pdf.get_version()
                if isinstance(v, (list, tuple)) and len(v) >= 2:
                    pdf_version = f"{v[0]}.{v[1]}"
            pdf.close()
        except Exception as e:
            raise PdfError.pdf_parse(str(e))
        return PdfInfo(
            page_count=page_count,
            pdf_version=pdf_version,
            has_images=False,
            image_count=0,
            file_size=len(pdf_bytes),
        )

    async def extract(self, pdf_bytes: bytes) -> ExtractionResult:
        """Extract PDF bytes to markdown. Graceful degradation: partial pages on error."""
        return await self.extract_with_progress(pdf_bytes, NoopProgress())

    async def extract_with_progress(
        self,
        pdf_bytes: bytes,
        callback: ProgressCallback,
    ) -> ExtractionResult:
        """Extract with page-level progress callbacks (1:1 with Rust extract_to_markdown_with_progress)."""
        try:
            import pypdfium2 as pdfium
        except ImportError as e:
            raise PdfError("pypdfium2 not installed") from e
        page_errors: List[PageError] = []
        pages: List[PageContent] = []
        images: List[ExtractedImage] = []
        pdf = pdfium.PdfDocument(pdf_bytes, autoclose=False)
        total_page_count = len(pdf)
        to_process = total_page_count
        if self.config.max_pages is not None:
            to_process = min(to_process, self.config.max_pages)
        callback.on_extraction_start(to_process)
        markdown_parts: List[str] = []
        for i in range(to_process):
            callback.on_page_start(i + 1, to_process)
            try:
                page = pdf.get_page(i)
                text_page = page.get_textpage()
                text = text_page.get_text_range() or ""
                text_page.close()
                page.close()
                include_pagenum = self.config.include_page_numbers
                md = (
                    f"# Page {i + 1}\n\n{text}"
                    if (include_pagenum and text.strip())
                    else (f"# Page {i + 1}\n\n" if include_pagenum else text)
                )
                if not include_pagenum and not text.strip():
                    md = ""
                markdown_parts.append(md)
                pages.append(
                    PageContent(page_number=i, text=text, markdown=md, images=[])
                )
                callback.on_page_complete(i + 1, len(md))
            except Exception as e:
                err = PdfError.processor(str(e))
                page_errors.append(PageError.new(i + 1, err))
                callback.on_page_error(i + 1, str(e))
        pdf.close()
        markdown = "\n\n".join(markdown_parts)
        callback.on_extraction_complete(to_process, len(pages))
        return ExtractionResult(
            page_count=total_page_count,
            markdown=markdown,
            pages=pages,
            images=images,
            metadata=DocumentMetadata(),
            page_errors=page_errors,
        )

    def extract_sync(self, pdf_bytes: bytes) -> ExtractionResult:
        """Synchronous extract (runs async in loop)."""
        import asyncio
        return asyncio.run(self.extract(pdf_bytes))
