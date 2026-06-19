from __future__ import annotations

from dataclasses import dataclass, field

from ado_client import ChangedFile
from config import Config, should_skip


@dataclass
class ReviewPlan:
    files: list[ChangedFile]
    skipped_overflow: list[ChangedFile] = field(default_factory=list)
    tier: str = "normal"


def plan_review(files: list[ChangedFile], cfg: Config) -> ReviewPlan:
    reviewable = [f for f in files
                  if f.change_type != "delete"
                  and not should_skip(f.path, cfg.skip_patterns)]
    total_lines = sum(f.lines_changed for f in reviewable)

    too_large = (total_lines > cfg.max_review_lines
                 or len(reviewable) > cfg.max_review_files)
    if too_large:
        kept = reviewable[: cfg.max_review_files]
        overflow = reviewable[cfg.max_review_files:]
        return ReviewPlan(files=kept, skipped_overflow=overflow, tier="too_large")

    tier = "normal" if total_lines <= cfg.single_shot_max_lines else "large"
    return ReviewPlan(files=reviewable, skipped_overflow=[], tier=tier)
