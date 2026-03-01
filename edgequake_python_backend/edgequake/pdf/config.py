# edgequake.pdf.config — PDF extraction config (1:1 with Rust config.rs)

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import List, Optional


class ExtractionMode(str, Enum):
    """Extraction mode (1:1 with Rust ExtractionMode)."""
    TEXT = "Text"
    VISION = "Vision"
    HYBRID = "Hybrid"


class OutputFormat(str, Enum):
    """Output format (1:1 with Rust OutputFormat)."""
    MARKDOWN = "Markdown"
    JSON = "Json"
    HTML = "Html"
    CHUNKS = "Chunks"


@dataclass
class LayoutConfig:
    """Layout detection configuration (1:1 with Rust LayoutConfig)."""
    detect_columns: bool = True
    detect_tables: bool = True
    detect_equations: bool = True
    column_gap_threshold: float = 20.0
    use_xy_cut: bool = True


@dataclass
class ImageOcrConfig:
    """LLM-based image OCR configuration (1:1 with Rust ImageOcrConfig)."""
    enabled: bool = False
    extract_text: bool = True
    generate_descriptions: bool = True
    analyze_charts: bool = False
    model: str = "gpt-4o-mini"
    min_image_size: int = 50
    max_images_per_page: int = 10
    detail_level: str = "auto"

    @classmethod
    def enabled_config(cls) -> "ImageOcrConfig":
        """Create config with image OCR enabled (1:1 with Rust ImageOcrConfig::enabled)."""
        return cls(enabled=True)

    def with_enabled(self, enabled: bool) -> "ImageOcrConfig":
        self.enabled = enabled
        return self

    def with_model(self, model: str) -> "ImageOcrConfig":
        self.model = model
        return self

    def with_detail(self, detail: str) -> "ImageOcrConfig":
        self.detail_level = detail
        return self

    def with_chart_analysis(self, enabled: bool) -> "ImageOcrConfig":
        self.analyze_charts = enabled
        return self


@dataclass
class PdfConfig:
    """PDF extraction configuration (1:1 with Rust PdfConfig)."""
    mode: ExtractionMode = ExtractionMode.TEXT
    output_format: OutputFormat = OutputFormat.MARKDOWN
    ocr_threshold: float = 0.8
    max_pages: Optional[int] = None
    include_page_numbers: bool = True
    extract_images: bool = True
    enhance_tables: bool = False
    ai_temperature: float = 0.1
    normalize_spacing: bool = True
    consolidate_headers: bool = True
    extract_figure_captions: bool = True
    enhance_readability: bool = False
    layout: LayoutConfig = field(default_factory=LayoutConfig)
    vision_dpi: int = 150
    quality_threshold: float = 0.5
    image_ocr: ImageOcrConfig = field(default_factory=ImageOcrConfig)

    def with_ocr_threshold(self, threshold: float) -> "PdfConfig":
        self.ocr_threshold = threshold
        return self

    def with_max_pages(self, max_pages: int) -> "PdfConfig":
        self.max_pages = max_pages
        return self

    def with_page_numbers(self, include: bool) -> "PdfConfig":
        self.include_page_numbers = include
        return self

    def with_image_extraction(self, extract: bool) -> "PdfConfig":
        self.extract_images = extract
        return self

    def with_table_enhancement(self, enhance: bool) -> "PdfConfig":
        self.enhance_tables = enhance
        return self

    def with_ai_temperature(self, temperature: float) -> "PdfConfig":
        self.ai_temperature = temperature
        return self

    def with_spacing_normalization(self, normalize: bool) -> "PdfConfig":
        self.normalize_spacing = normalize
        return self

    def with_header_consolidation(self, consolidate: bool) -> "PdfConfig":
        self.consolidate_headers = consolidate
        return self

    def with_figure_captions(self, extract: bool) -> "PdfConfig":
        self.extract_figure_captions = extract
        return self

    def with_readability_enhancement(self, enhance: bool) -> "PdfConfig":
        self.enhance_readability = enhance
        return self

    def with_mode(self, mode: ExtractionMode) -> "PdfConfig":
        self.mode = mode
        return self

    def with_output_format(self, fmt: OutputFormat) -> "PdfConfig":
        self.output_format = fmt
        return self

    def with_layout(self, layout: LayoutConfig) -> "PdfConfig":
        self.layout = layout
        return self

    def with_vision_dpi(self, dpi: int) -> "PdfConfig":
        self.vision_dpi = dpi
        return self

    def with_quality_threshold(self, threshold: float) -> "PdfConfig":
        self.quality_threshold = threshold
        return self

    def with_vision_mode(self) -> "PdfConfig":
        self.mode = ExtractionMode.VISION
        return self

    def with_hybrid_mode(self) -> "PdfConfig":
        self.mode = ExtractionMode.HYBRID
        return self

    def with_image_ocr(self, config: ImageOcrConfig) -> "PdfConfig":
        self.image_ocr = config
        return self

    def with_image_ocr_enabled(self) -> "PdfConfig":
        self.image_ocr = ImageOcrConfig.enabled_config()
        return self

    def validate(self) -> None:
        """Validate configuration (1:1 with Rust PdfConfig::validate). Raises ConfigError."""
        if not (0.0 <= self.ocr_threshold <= 1.0):
            raise ConfigError("ocr_threshold must be between 0.0 and 1.0")
        if not (0.0 <= self.quality_threshold <= 1.0):
            raise ConfigError("quality_threshold must be between 0.0 and 1.0")
        if not (0.0 <= self.ai_temperature <= 2.0):
            raise ConfigError("ai_temperature must be between 0.0 and 2.0")
        if not (72 <= self.vision_dpi <= 600):
            raise ConfigError("vision_dpi must be between 72 and 600")
        if self.layout.column_gap_threshold < 0.0:
            raise ConfigError("column_gap_threshold must be non-negative")


class ConfigError(Exception):
    """Configuration error (1:1 with Rust ConfigError)."""
    pass
