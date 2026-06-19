from __future__ import annotations

import argparse
import logging
import os

from app import build_dependencies
from config import Config
from orchestrator import run_review

logging.basicConfig(level=logging.INFO)


def main() -> None:
    p = argparse.ArgumentParser(description="Run one PR review locally.")
    p.add_argument("--project", required=True)
    p.add_argument("--repo", required=True, help="repository id")
    p.add_argument("--pr", required=True, type=int)
    args = p.parse_args()

    cfg = Config.from_env(os.environ)
    ado, model_client, store = build_dependencies(cfg)
    pr = ado.get_pull_request(args.project, args.repo, args.pr)
    run_review(ado, model_client, store, cfg,
               project=args.project, repo_id=args.repo,
               pr_id=pr.pr_id, head_sha=pr.head_sha)


if __name__ == "__main__":
    main()
