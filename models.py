"""Pydantic contracts shared by the search tools and final report."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Question(BaseModel):
    text: str = Field(min_length=3, max_length=500)

    @field_validator("text")
    @classmethod
    def trim_question(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Enter a longer question or claim.")
        return value


class Evidence(BaseModel):
    kind: Literal["pdf", "web"]
    title: str = Field(min_length=1)
    location: str = Field(min_length=1)
    snippet: str = Field(min_length=1)


class ToolCall(BaseModel):
    """One step of the agent loop: which tool ran, with what query, and how many hits."""

    tool: Literal["pdf_search", "web_search"]
    query: str
    source: Literal["agent", "fallback"] = "agent"
    hits: int = Field(ge=0)
    error: str | None = None


class DuelReport(BaseModel):
    question: str = Field(min_length=3)
    verdict: Literal["AGREE", "CONFLICT", "INSUFFICIENT"]
    answer: str = Field(min_length=1)
    pdf_evidence: list[Evidence] = Field(default_factory=list)
    web_evidence: list[Evidence] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)


class Review(BaseModel):
    verdict: Literal["AGREE", "CONFLICT", "INSUFFICIENT"]
    reason: str = Field(min_length=5)
