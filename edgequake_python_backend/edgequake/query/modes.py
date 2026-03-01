# edgequake.query.modes — Query modes (1:1 with Rust modes.rs)

from __future__ import annotations

from enum import Enum


class QueryMode(str, Enum):
    """Query mode determining the search strategy (1:1 with Rust QueryMode)."""

    NAIVE = "naive"
    LOCAL = "local"
    GLOBAL = "global"
    HYBRID = "hybrid"
    MIX = "mix"

    @classmethod
    def all(cls) -> list["QueryMode"]:
        return [cls.NAIVE, cls.LOCAL, cls.GLOBAL, cls.HYBRID, cls.MIX]

    def as_str(self) -> str:
        return self.value

    @classmethod
    def parse(cls, s: str) -> "QueryMode | None":
        try:
            return cls(s.lower())
        except ValueError:
            return None

    def uses_vector_search(self) -> bool:
        return self in (QueryMode.NAIVE, QueryMode.LOCAL, QueryMode.HYBRID, QueryMode.MIX)

    def uses_graph(self) -> bool:
        return self in (QueryMode.LOCAL, QueryMode.GLOBAL, QueryMode.HYBRID, QueryMode.MIX)
