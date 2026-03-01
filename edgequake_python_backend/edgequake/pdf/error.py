# edgequake.pdf.error — PDF extraction errors (1:1 with Rust error.rs)

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


class PdfError(Exception):
    """PDF-level error (1:1 with Rust PdfError enum variants)."""

    def __init__(
        self,
        message: str,
        *,
        kind: str = "PdfParse",
    ):
        super().__init__(message)
        self.message = message
        self.kind = kind

    def is_recoverable(self) -> bool:
        """True if extraction can continue despite this error (1:1 with Rust)."""
        return self.kind in (
            "PageExtraction",
            "FontDecoding",
            "ImageProcessing",
            "OcrProcessing",
            "Processor",
        )

    @classmethod
    def page_error(cls, page: int, message: str) -> "PdfError":
        """Create a page extraction error (1:1 with Rust PdfError::page_error)."""
        return cls(f"Page {page}: {message}", kind="PageExtraction")

    @classmethod
    def pdf_parse(cls, message: str) -> "PdfError":
        return cls(message, kind="PdfParse")

    @classmethod
    def ai_processing(cls, message: str) -> "PdfError":
        return cls(message, kind="AiProcessing")

    @classmethod
    def io(cls, message: str) -> "PdfError":
        return cls(message, kind="Io")

    @classmethod
    def image_processing(cls, message: str) -> "PdfError":
        return cls(message, kind="ImageProcessing")

    @classmethod
    def ocr_processing(cls, message: str) -> "PdfError":
        return cls(message, kind="OcrProcessing")

    @classmethod
    def rendering(cls, message: str) -> "PdfError":
        return cls(message, kind="Rendering")

    @classmethod
    def config(cls, message: str) -> "PdfError":
        return cls(message, kind="Config")

    @classmethod
    def processor(cls, message: str) -> "PdfError":
        return cls(message, kind="Processor")

    @classmethod
    def unsupported(cls, message: str) -> "PdfError":
        return cls(message, kind="Unsupported")

    @classmethod
    def encrypted(cls) -> "PdfError":
        return cls("Encrypted PDF: password required", kind="Encrypted")

    @classmethod
    def font_decoding(cls, message: str) -> "PdfError":
        return cls(message, kind="FontDecoding")

    @classmethod
    def backend(cls, message: str) -> "PdfError":
        return cls(message, kind="Backend")


@dataclass
class PageError:
    """Per-page extraction error (1:1 with Rust PageError)."""

    page: int  # 1-indexed for user display
    error: PdfError
    partial_content: Optional[str] = None

    @property
    def page_number(self) -> int:
        """Alias for page (backward compatibility)."""
        return self.page

    @property
    def message(self) -> str:
        """Error message (backward compatibility)."""
        return str(self.error)

    def __str__(self) -> str:
        return f"Page {self.page}: {self.error}"

    @classmethod
    def new(cls, page: int, error: PdfError) -> "PageError":
        """Create a new page error (1:1 with Rust PageError::new)."""
        return cls(page=page, error=error, partial_content=None)

    @classmethod
    def with_partial(
        cls, page: int, error: PdfError, content: str
    ) -> "PageError":
        """Create a page error with partial content (1:1 with Rust PageError::with_partial)."""
        return cls(page=page, error=error, partial_content=content)
