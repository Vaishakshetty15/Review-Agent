from __future__ import annotations

import logging
from dataclasses import dataclass, field

from ado_client import ChangedFile
from config import Config, should_skip
from reviewer import build_manifest, review_chunk, select_context

logger = logging.getLogger("pr_review")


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


def render_summary(results, overflow) -> str:
    verdicts = [r.verdict for r in results]
    verdict = ("request_changes" if "request_changes" in verdicts
               else "comment" if "comment" in verdicts else "approve")
    total = sum(len(r.findings) for r in results)
    lines = [f"## AI Review (advisory) — verdict: **{verdict}**",
             f"{total} finding(s) across {len(results)} file(s)."]
    for r in results:
        if r.summary:
            lines.append(f"- {r.summary}")
    if overflow:
        names = ", ".join(f.path for f in overflow)
        lines.append(f"\n_Skipped (PR too large): {names}_")
    return "\n".join(lines)


def run_review(ado, model_client, store, cfg, *, project, repo_id, pr_id, head_sha):
    if not store.claim_review(pr_id, head_sha):
        logger.info("pr=%s sha=%s already claimed; skipping", pr_id, head_sha)
        return

    try:
        all_files = ado.get_changed_files(project, repo_id, pr_id)
        plan = plan_review(all_files, cfg)
        manifest = build_manifest(plan.files)

        results = []
        all_findings = []
        failed_files = []
        for f in plan.files:
            try:
                content = ado.get_file_content(project, repo_id, f.path, head_sha)
                chunk = select_context(f, content, content, cfg)
                result = review_chunk(model_client, cfg.model_endpoint,
                                      cfg.max_output_tokens, manifest, chunk)
                results.append(result)
                all_findings.extend(result.findings)
            except Exception:
                logger.exception("file review failed: pr=%s file=%s", pr_id, f.path)
                failed_files.append(f)

        if not results:  # total failure (e.g. model endpoint down)
            ado.post_summary_thread(project, repo_id, pr_id,
                                    "## AI Review\nAutomated review unavailable "
                                    "(model error); it will retry on the next update.")
            store.release_review(pr_id, head_sha)
            logger.warning("pr=%s sha=%s all files failed; released claim",
                           pr_id, head_sha)
            return

        skipped = plan.skipped_overflow + failed_files
        ado.post_summary_thread(project, repo_id, pr_id,
                                render_summary(results, skipped))

        to_post = store.new_findings(pr_id, all_findings)
        for finding in to_post:
            tid = ado.post_inline_thread(project, repo_id, pr_id,
                                         finding.file, finding.line, finding.message)
            store.record_posted(pr_id, finding, tid)

        store.complete_review(pr_id, head_sha)
        logger.info("pr=%s sha=%s reviewed: %d findings, %d skipped",
                    pr_id, head_sha, len(to_post), len(skipped))
    except Exception:
        logger.exception("review failed for pr=%s sha=%s", pr_id, head_sha)
        store.release_review(pr_id, head_sha)
        raise
