from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from typing import Iterable, Mapping

DEFAULT_SKIP_PATTERNS = (
    "*.lock",
    "**/package-lock.json",
    "**/yarn.lock",
    "**/*.min.js",
    "**/*.min.css",
    "dist/**",
    "build/**",
    "**/__generated__/**",
    "**/*.png",
    "**/*.jpg",
    "**/*.gif",
    "**/*.pdf",
    "**/*.zip",
)


@dataclass(frozen=True)
class Config:
    ado_org_url: str
    ado_pat: str
    webhook_secret: str
    model_endpoint: str
    max_output_tokens: int
    lakebase_dsn: str | None
    single_shot_max_lines: int
    large_file_lines: int
    whole_file_max_lines: int
    max_review_lines: int
    max_review_files: int
    diff_context_lines: int
    max_parallel_chunks: int
    skip_patterns: tuple[str, ...]

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Config":
        def _int(key: str, default: int) -> int:
            return int(env.get(key, default))

        extra = env.get("SKIP_PATTERNS")
        skip = tuple(p.strip() for p in extra.split(",")) if extra else DEFAULT_SKIP_PATTERNS
        return cls(
            ado_org_url=env["ADO_ORG_URL"],
            ado_pat=env["ADO_PAT"],
            webhook_secret=env["WEBHOOK_SECRET"],
            model_endpoint=env["MODEL_ENDPOINT"],
            max_output_tokens=_int("MAX_OUTPUT_TOKENS", 8000),
            lakebase_dsn=env.get("LAKEBASE_DSN"),
            single_shot_max_lines=_int("SINGLE_SHOT_MAX_LINES", 1500),
            large_file_lines=_int("LARGE_FILE_LINES", 800),
            whole_file_max_lines=_int("WHOLE_FILE_MAX_LINES", 400),
            max_review_lines=_int("MAX_REVIEW_LINES", 6000),
            max_review_files=_int("MAX_REVIEW_FILES", 40),
            diff_context_lines=_int("DIFF_CONTEXT_LINES", 30),
            max_parallel_chunks=_int("MAX_PARALLEL_CHUNKS", 4),
            skip_patterns=skip,
        )


def should_skip(path: str, patterns: Iterable[str]) -> bool:
    return any(
        fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(path, pat.replace("**/", ""))
        for pat in patterns
    )
