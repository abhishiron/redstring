"""Extraction schemas (YAML): entity types and relations a run may extract, with each relation's allowed subject and
object types (the type table). Built-ins live in redstring/schemas/."""
import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, PrivateAttr, model_validator

from redstring.claims import Claim

SCHEMA_DIR = Path(__file__).parent / "schemas"
MAX_ENTITY_WORDS = 8
NAMED_TYPES = {"person", "org", "product", "place"}  # must be proper names; events may be descriptive ("the trial")
# A finite verb inside a name means the model packed a clause ("the Vision Pro costs $3,499") into an entity slot.
_CLAUSE = re.compile(r"\b(?:is|are|was|were|be|been|has|have|had|will|would|can|could|should|may|might|must|"
                     r"said|says|became|becomes|costs?|plans?|wants?|did|does|do)\b")  # lowercase only: "Will Smith"


def is_clause(name: str) -> bool:
    return len(name.split()) > MAX_ENTITY_WORDS or bool(_CLAUSE.search(name))


class Relation(BaseModel):
    description: str
    id: str | None = None  # external label (Re-DocRED P-id) used for scoring
    hint: str = ""  # direction / disambiguation line shown in the prompt of an untyped schema
    subject: list[str] = []  # allowed subject types; empty = any
    object: list[str] = []


class Schema(BaseModel):
    name: str
    description: str = ""
    entity_types: dict[str, str] = Field(min_length=1)
    relations: dict[str, Relation] = Field(min_length=1)
    # strict: both entities in the evidence or the sentence before/after (news); loose: one in the evidence, the
    # other anywhere in the document (Re-DocRED, whose facts span the document)
    grounding: Literal["strict", "loose"] = "strict"
    _builtin: bool = PrivateAttr(default=False)

    @property
    def builtin(self) -> bool:
        """Loaded from redstring/schemas/ (news, redocred): prompt and sentences stay exactly as in Phase 2."""
        return self._builtin

    @model_validator(mode="after")
    def _types_declared(self):
        for key, rel in self.relations.items():
            unknown = set(rel.subject + rel.object) - self.entity_types.keys()
            if unknown:
                raise ValueError(f"relation {key!r} uses undeclared entity types {sorted(unknown)}")
        ids = [r.id for r in self.relations.values() if r.id]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate relation ids")
        return self

    def check(self, claim: Claim) -> str | None:
        """Reason the claim breaks the schema, or None if it fits."""
        rel = self.relations.get(claim.relation)
        if rel is None:
            return f"unknown_relation:{claim.relation}"
        for role, ent, allowed in (("subject", claim.subject, rel.subject), ("object", claim.object, rel.object)):
            if ent.type not in self.entity_types:
                return f"unknown_type:{role}:{ent.type}"
            if allowed and ent.type not in allowed:
                return f"type_not_allowed:{role}:{ent.type}"
        for role, ent in (("subject", claim.subject), ("object", claim.object)):
            if is_clause(ent.name):
                return f"entity_is_clause:{role}"
            if ent.type in NAMED_TYPES and not any(ch.isupper() or ch.isdigit() for ch in ent.name):
                return f"entity_not_named:{role}"  # "publishers", "fediverse": a common noun, not a named entity
        if claim.subject.name.casefold() == claim.object.name.casefold():
            return "same_entity"
        return None


def load_schema(name_or_path: str | Path) -> Schema:
    """A built-in name ("news", "redocred") or a path to a user's YAML file."""
    path = Path(name_or_path)
    if not path.suffix:
        path = SCHEMA_DIR / f"{name_or_path}.yaml"
    schema = Schema.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    schema._builtin = path.resolve().parent == SCHEMA_DIR.resolve()
    return schema
