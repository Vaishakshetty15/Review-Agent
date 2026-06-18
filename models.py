from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from enum import Enum


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


class Category(str, Enum):
    security = "security"
    correctness = "correctness"
    performance = "performance"
    maintainability = "maintainability"
    style = "style"


class Verdict(str, Enum):
    approve = "approve"
    comment = "comment"
    request_changes = "request_changes"


@dataclass
class Finding:
    file: str
    line: int
    severity: str
    category: str
    message: str
    suggestion: str | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "Finding":
        return cls(
            file=d["file"],
            line=int(d["line"]),
            severity=d.get("severity", "info"),
            category=d.get("category", "correctness"),
            message=d["message"],
            suggestion=d.get("suggestion"),
        )


@dataclass
class ReviewResult:
    summary: str
    verdict: str
    findings: list[Finding]

    @classmethod
    def from_dict(cls, d: dict) -> "ReviewResult":
        return cls(
            summary=d.get("summary", ""),
            verdict=d.get("verdict", "comment"),
            findings=[Finding.from_dict(f) for f in d.get("findings", [])],
        )


_WS = re.compile(r"\s+")


def normalize_message(msg: str) -> str:
    return _WS.sub(" ", msg.strip().lower())


def finding_hash(f: Finding) -> str:
    key = f"{f.file}\x00{f.line}\x00{normalize_message(f.message)}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
