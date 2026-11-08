"""Modelos de datos ligeros usados por el bot."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Offer:
    offer_id: str
    title: str
    url: str
    company: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Offer":
        return cls(
            offer_id=str(data.get("offer_id") or data.get("id") or ""),
            title=str(data.get("title") or data.get("titulo") or ""),
            url=str(data.get("url") or ""),
            company=str(data.get("company") or data.get("empresa") or ""),
        )


@dataclass
class ApplicationResult:
    offer_id: str
    title: str
    url: str
    status: str
    company: str = ""
    note: str = ""
    applied_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    @property
    def applied(self) -> bool:
        return self.status == "applied"

    def as_dict(self) -> dict[str, Any]:
        return {
            "offer_id": self.offer_id,
            "title": self.title,
            "company": self.company,
            "url": self.url,
            "status": self.status,
            "note": self.note,
            "applied_at": self.applied_at,
        }


@dataclass
class SessionSummary:
    started_at: str
    finished_at: str = ""
    considered: int = 0
    applied: int = 0
    skipped: int = 0
    simulated: int = 0
    errors: int = 0
    message: str = ""
    run_id: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "considered": self.considered,
            "applied": self.applied,
            "skipped": self.skipped,
            "simulated": self.simulated,
            "errors": self.errors,
            "message": self.message,
            "run_id": self.run_id,
        }
