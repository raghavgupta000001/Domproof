"""The compiler accepts a closed instruction set. The runner owns all effects."""

import re
from dataclasses import dataclass
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Site = Literal["github", "lab", "wikipedia", "rail", "pypi", "jobs"]
Op = Literal["open", "click", "fill", "enter", "verify", "extract"]
SPEC = (
    ("open", "/search?type=repositories"),
    ("click", "textbox"),
    ("fill", "$query"),
    ("enter", "Enter"),
    ("verify", "$query"),
    ("extract", "$limit"),
)


def spec(site: Site):
    if site in {"wikipedia", "rail", "pypi", "jobs"}:
        return (("open", "$query"), ("verify", "$query"), ("extract", "$limit"))
    return SPEC


class Stop(Exception):
    """Only constant diagnostic codes are exposed to the caller."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Inputs(Strict):
    query: str = Field(min_length=1, max_length=120)
    limit: int = Field(default=5, ge=1, le=5)

    @field_validator("query")
    @classmethod
    def check_query(cls, value: str) -> str:
        if (
            not value.isprintable()
            or value != " ".join(value.split())
            or not re.search(r"\w", value)
        ):
            raise ValueError("invalid query")
        if re.search(
            r"(?i)(password|api.?key|access.?token|cookie|secret|bearer |gh[pousr]_|github_pat_|\bsk-|AKIA[A-Z0-9]{16}|https?://|@)",
            value,
        ):
            raise ValueError("public topics only")
        return value


class Step(Strict):
    op: Op
    arg: str


class Workflow(Strict):
    site: Site
    label: str = Field(min_length=1, max_length=60, pattern=r"^[\w .\-]+$")
    steps: tuple[Step, ...]

    @model_validator(mode="after")
    def validate_sequence(self) -> Self:
        if tuple((s.op, s.arg) for s in self.steps) != spec(self.site) or not self.label.strip():
            raise ValueError("invalid search workflow")
        return self

    def relabel(self, label: str) -> Self:
        return Workflow(site=self.site, label=label, steps=self.steps)


@dataclass(frozen=True)
class Event:
    op: Op
    value: str | int
    elapsed_ms: int


def compile_trace(site: Site, label: str, inputs: Inputs, trace: list[Event]) -> Workflow:
    """Bind by step provenance, never by replacing substrings of recorded text."""
    bindings = {"$query": inputs.query, "$limit": inputs.limit}
    steps = []
    for event, (op, slot) in zip(trace, spec(site), strict=True):
        if event.op != op or event.value != bindings.get(slot, slot):
            raise Stop("TRACE_MISMATCH")
        steps.append(Step(op=event.op, arg=slot))
    return Workflow(site=site, label=label, steps=tuple(steps))
