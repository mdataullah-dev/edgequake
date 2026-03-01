# edgequake.pipeline.prompts.entity_extraction — SOTA entity extraction prompts (1:1 with Rust)

from __future__ import annotations

DEFAULT_TUPLE_DELIMITER = "<|#|>"
DEFAULT_COMPLETION_DELIMITER = "<|COMPLETE|>"

# Default entity types (1:1 with Rust default_entity_types)
default_entity_types = [
    "PERSON",
    "ORGANIZATION",
    "LOCATION",
    "EVENT",
    "CONCEPT",
    "TECHNOLOGY",
    "PRODUCT",
    "Other",
]


class EntityExtractionPrompts:
    """SOTA Entity Extraction Prompts (1:1 with Rust)."""

    def __init__(
        self,
        tuple_delimiter: str = DEFAULT_TUPLE_DELIMITER,
        completion_delimiter: str = DEFAULT_COMPLETION_DELIMITER,
    ):
        self.tuple_delimiter = tuple_delimiter
        self.completion_delimiter = completion_delimiter

    @classmethod
    def new(cls, tuple_delimiter: str, completion_delimiter: str) -> "EntityExtractionPrompts":
        return cls(tuple_delimiter=tuple_delimiter, completion_delimiter=completion_delimiter)

    def _get_examples(self) -> str:
        td = self.tuple_delimiter
        return f"""
Example 1:
<Input Text>
while Alex clenched his jaw, the buzz of frustration dull against the backdrop of Taylor's authoritarian certainty.

<Output>
entity{td}Alex{td}PERSON{td}Alex is a character who experiences frustration.
entity{td}Taylor{td}PERSON{td}Taylor is a character with authoritarian certainty.
relation{td}Alex{td}Taylor{td}frustration, conflict{td}Alex feels frustration toward Taylor's certainty.
{self.completion_delimiter}
"""

    def system_prompt(
        self, entity_types: list[str], language: str = "English"
    ) -> str:
        entity_types_str = ", ".join(entity_types)
        examples = self._get_examples()
        return f"""---Role---
You are a Knowledge Graph Specialist responsible for extracting entities and relationships from the input text.

---Instructions---
1.  **Entity Extraction & Output:**
    *   **Identification:** Identify clearly defined and meaningful entities in the input text.
    *   **Entity Details:** For each identified entity, extract the following information:
        *   `entity_name`: The name of the entity. If the entity name is case-insensitive, capitalize the first letter of each significant word (title case). Ensure **consistent naming** across the entire extraction process.
        *   `entity_type`: Categorize the entity using one of the following types: `{entity_types_str}`. If none of the provided entity types apply, classify it as `Other`.
        *   `entity_description`: Provide a concise yet comprehensive description of the entity's attributes and activities, based *solely* on the information present in the input text.
    *   **Output Format - Entities:** Output a total of 4 fields for each entity, delimited by `{self.tuple_delimiter}`, on a single line. The first field *must* be the literal string `entity`.
        *   Format: `entity{self.tuple_delimiter}entity_name{self.tuple_delimiter}entity_type{self.tuple_delimiter}entity_description`

2.  **Relationship Extraction & Output:**
    *   **Identification:** Identify direct, clearly stated, and meaningful relationships between previously extracted entities.
    *   **Relationship Details:** For each binary relationship, extract: source_entity, target_entity, relationship_keywords, relationship_description.
    *   **Output Format - Relationships:** Output a total of 5 fields per relationship, delimited by `{self.tuple_delimiter}`, on a single line. The first field *must* be the literal string `relation`.
        *   Format: `relation{self.tuple_delimiter}source_entity{self.tuple_delimiter}target_entity{self.tuple_delimiter}relationship_keywords{self.tuple_delimiter}relationship_description`

3.  **Delimiter Usage Protocol:** The `{self.tuple_delimiter}` is a complete, atomic marker and **must not be filled with content**.

4.  **Output Order:** Output all extracted entities first, followed by all extracted relationships.

5.  **Completion Signal:** Output the literal string `{self.completion_delimiter}` only after all entities and relationships have been completely extracted.

---Examples---
{examples}"""

    def user_prompt(
        self, input_text: str, entity_types: list[str], language: str = "English"
    ) -> str:
        entity_types_str = ", ".join(entity_types)
        return f"""---Task---
Extract entities and relationships from the input text below.

---Instructions---
1. Strictly adhere to all format requirements for entity and relationship lists.
2. Output *only* the extracted list of entities and relationships. No introductory or concluding remarks.
3. Output `{self.completion_delimiter}` as the final line after all extractions.
4. Ensure the output language is {language}.

---Data to be Processed---
<Entity_types>
[{entity_types_str}]

<Input Text>
```
{input_text}
```

<Output>"""

    def continue_extraction_prompt(self, language: str = "English") -> str:
        return f"""---Task---
Based on the last extraction task, identify and extract any **missed or incorrectly formatted** entities and relationships from the input text.

---Instructions---
1. Follow all format requirements from the system instructions.
2. Do NOT re-output entities and relationships that were correctly extracted.
3. Output `{self.completion_delimiter}` as the final line.
4. Ensure the output language is {language}.

<Output>"""
