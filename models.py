"""Shared Pydantic models for the Career Dude Scraper service."""

from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, HttpUrl, field_validator, Field


class Job(BaseModel):
    """Normalised job record returned by every scraper.
    Matches the shape the Rust discovery handler expects.
    """
    title: str
    company: str
    location: str = "Remote"
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    description: str = ""
    url: str
    source: str                  # e.g. "RemoteOK", "WeWorkRemotely"
    tags: list[str] = []

    @field_validator("title", "company", mode="before")
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v

    @field_validator("description", mode="before")
    @classmethod
    def truncate_description(cls, v: str) -> str:
        """Cap at 1000 chars — Rust backend stores first 500 anyway."""
        return (v or "")[:1000].strip()


class ScrapeRequest(BaseModel):
    query: str = Field(..., max_length=256)   # e.g. "senior backend engineer"
    location: str = Field("", max_length=128) # e.g. "London" or "remote"
    sources: list[str] = []                   # empty = all enabled sources
    max_per_source: int = Field(20, ge=1, le=50)


class ScrapeResponse(BaseModel):
    jobs: list[Job]
    sources_used: list[str]
    total: int


class ExtractRequest(BaseModel):
    """Extract job description text from a single URL."""
    url: str = Field(..., max_length=2048)


class ExtractResponse(BaseModel):
    url: str
    title: str = ""
    company: str = ""
    description: str
    success: bool
