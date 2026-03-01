# edgequake.pipeline.prompts.normalizer — Entity name normalization (1:1 with Rust BR0008)

from __future__ import annotations


def _to_title_case(word: str) -> str:
    if not word:
        return ""
    return word[0].upper() + word[1:].lower()


def normalize_entity_name(raw_name: str) -> str:
    """Normalize entity name: trim, remove The/A/An, remove 's, title case, UPPER_UNDERSCORE (1:1 with Rust)."""
    trimmed = raw_name.strip()
    for prefix in ("The ", "the ", "A ", "a ", "An ", "an "):
        if trimmed.startswith(prefix):
            trimmed = trimmed[len(prefix) :]
            break
    parts: list[str] = []
    for word in trimmed.split():
        if not word:
            continue
        # Remove possessive: 's or 's (straight/curly apostrophe)
        w = word[:-2] if (word.endswith("'s") or word.endswith("'s")) else word
        parts.append(_to_title_case(w))
    return "_".join(parts).upper()
