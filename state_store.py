from __future__ import annotations

from typing import Callable, Protocol

from models import Finding, finding_hash


class StateStore(Protocol):
    def claim_review(self, pr_id: int, head_sha: str) -> bool: ...
    def complete_review(self, pr_id: int, head_sha: str) -> None: ...
    def new_findings(self, pr_id: int, findings: list[Finding]) -> list[Finding]: ...
    def record_posted(self, pr_id: int, finding: Finding, thread_id: int) -> None: ...
    def release_review(self, pr_id: int, head_sha: str) -> None: ...


class InMemoryStateStore:
    """Per-instance fallback. Not shared across instances."""

    def __init__(self) -> None:
        self._claims: set[tuple[int, str]] = set()
        self._posted: set[tuple[int, str]] = set()

    def claim_review(self, pr_id: int, head_sha: str) -> bool:
        key = (pr_id, head_sha)
        if key in self._claims:
            return False
        self._claims.add(key)
        return True

    def release_review(self, pr_id: int, head_sha: str) -> None:
        self._claims.discard((pr_id, head_sha))

    def complete_review(self, pr_id: int, head_sha: str) -> None:
        self._claims.add((pr_id, head_sha))

    def new_findings(self, pr_id: int, findings: list[Finding]) -> list[Finding]:
        return [f for f in findings if (pr_id, finding_hash(f)) not in self._posted]

    def record_posted(self, pr_id: int, finding: Finding, thread_id: int) -> None:
        self._posted.add((pr_id, finding_hash(finding)))


_SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews (
    pull_request_id BIGINT NOT NULL,
    head_commit_sha TEXT NOT NULL,
    status TEXT NOT NULL,
    reviewed_at TIMESTAMPTZ,
    PRIMARY KEY (pull_request_id, head_commit_sha)
);
CREATE TABLE IF NOT EXISTS finding_hashes (
    pull_request_id BIGINT NOT NULL,
    finding_hash TEXT NOT NULL,
    thread_id BIGINT,
    posted_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (pull_request_id, finding_hash)
);
"""


class LakebaseStateStore:
    def __init__(self, conn_factory: Callable[[], "object"]) -> None:
        self._conn_factory = conn_factory

    def ensure_schema(self) -> None:
        with self._conn_factory() as conn, conn.cursor() as cur:
            cur.execute(_SCHEMA)
            conn.commit()

    def claim_review(self, pr_id: int, head_sha: str) -> bool:
        with self._conn_factory() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO reviews (pull_request_id, head_commit_sha, status) "
                "VALUES (%s, %s, 'claimed') ON CONFLICT DO NOTHING",
                (pr_id, head_sha),
            )
            conn.commit()
            return cur.rowcount == 1

    def release_review(self, pr_id: int, head_sha: str) -> None:
        with self._conn_factory() as conn, conn.cursor() as cur:
            cur.execute(
                "DELETE FROM reviews WHERE pull_request_id=%s "
                "AND head_commit_sha=%s AND status='claimed'",
                (pr_id, head_sha),
            )
            conn.commit()

    def complete_review(self, pr_id: int, head_sha: str) -> None:
        with self._conn_factory() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE reviews SET status='completed', reviewed_at=now() "
                "WHERE pull_request_id=%s AND head_commit_sha=%s",
                (pr_id, head_sha),
            )
            conn.commit()

    def new_findings(self, pr_id: int, findings: list[Finding]) -> list[Finding]:
        if not findings:
            return []
        hashes = {finding_hash(f): f for f in findings}
        with self._conn_factory() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT finding_hash FROM finding_hashes "
                "WHERE pull_request_id=%s AND finding_hash = ANY(%s)",
                (pr_id, list(hashes.keys())),
            )
            seen = {row[0] for row in cur.fetchall()}
        return [f for h, f in hashes.items() if h not in seen]

    def record_posted(self, pr_id: int, finding: Finding, thread_id: int) -> None:
        with self._conn_factory() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO finding_hashes (pull_request_id, finding_hash, thread_id) "
                "VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (pr_id, finding_hash(finding), thread_id),
            )
            conn.commit()
