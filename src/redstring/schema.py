"""Extraction schemas (YAML): entity types and relations a run may extract. Built-ins live in redstring/schemas/."""
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

from redstring.claims import Claim

SCHEMA_DIR = Path(__file__).parent / "schemas"


class Relation(BaseModel):
    description: str
    id: str | None = None  # external label (Re-DocRED P-id) used for scoring
    subject: list[str] = []  # allowed subject types; empty = any
    object: list[str] = []


class Schema(BaseModel):
    name: str
    description: str = ""
    entity_types: dict[str, str] = Field(min_length=1)
    relations: dict[str, Relation] = Field(min_length=1)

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
        return None


def load_schema(name_or_path: str | Path) -> Schema:
    """A built-in name ("news", "redocred") or a path to a user's YAML file."""
    path = Path(name_or_path)
    if not path.suffix:
        path = SCHEMA_DIR / f"{name_or_path}.yaml"
    return Schema.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
