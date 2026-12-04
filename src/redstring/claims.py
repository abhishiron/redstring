"""Claim records: one extracted relationship with its own verbatim evidence span. Graph edges later summarise claims."""
import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# asserted: the text states it as fact. planned / in_talks / testing: not done yet. denied: the text says it is not so.
# reported_by_other: the article attributes it to another outlet or source. Only EDGE_STATUSES become graph edges.
STATUSES = ("asserted", "planned", "in_talks", "testing", "denied", "reported_by_other")
Status = Literal["asserted", "planned", "in_talks", "testing", "denied", "reported_by_other"]
EDGE_STATUSES = frozenset({"asserted"})


class Entity(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str = Field(min_length=1)  # surface form as written in the text
    type: str = Field(min_length=1)  # one of the schema's entity types
    aliases: tuple[str, ...] = ()  # other surface forms in the same chunk
    normalized: str | None = None  # ISO date, "26300000000 USD", canonical role...

    def names(self) -> list[str]:
        return [self.name, *self.aliases]


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True)
    doc_id: str
    start: int = Field(ge=0)  # character offsets into the document text, end exclusive
    end: int
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")  # of the span text doc[start:end]
    text: str

    @model_validator(mode="after")
    def _consistent(self):
        if self.end <= self.start:
            raise ValueError("evidence end must be after start")
        if self.end - self.start != len(self.text):
            raise ValueError("evidence text length does not match its offsets")
        if text_hash(self.text) != self.sha256:
            raise ValueError("evidence sha256 does not match its text")
        return self


class Claim(BaseModel):
    model_config = ConfigDict(frozen=True)
    subject: Entity
    relation: str = Field(min_length=1)
    object: Entity
    properties: dict[str, str | int | float | bool] = {}
    status: Status = "asserted"
    evidence: Evidence
    confidence: float = Field(ge=0.0, le=1.0)  # extraction confidence; Phase 3 replaces the model's self-report
    # where the entities were found: both in the evidence, one only in the sentence before/after, or one only
    # elsewhere in the document (grounding.grounding_distance); a Phase 3 confidence input
    grounding_distance: Literal["same_sentence", "adjacent", "document"] | None = None
    prompt_version: str
    model: str

    @property
    def is_edge(self) -> bool:
        """Default graph policy: only asserted claims become edges; the rest stay as claims."""
        return self.status in EDGE_STATUSES

    @property
    def id(self) -> str:
        """Stable id: same document span + same triple = same claim."""
        key = [self.evidence.doc_id, self.evidence.start, self.evidence.end,
               self.subject.name, self.relation, self.object.name]
        return text_hash(json.dumps(key))[:16]
