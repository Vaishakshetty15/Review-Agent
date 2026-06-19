from __future__ import annotations

import logging
import os

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

from ado_client import AdoClient
from config import Config
from orchestrator import run_review
from state_store import InMemoryStateStore, LakebaseStateStore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("pr_review")

cfg = Config.from_env(os.environ)
app = FastAPI(title="PR Review Agent")


def _model_client(cfg: Config):
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient().serving_endpoints.get_open_ai_client()


def _store(cfg: Config):
    if not cfg.lakebase_dsn:
        logger.warning("LAKEBASE_DSN unset; using in-memory store (single-instance)")
        return InMemoryStateStore()
    import psycopg
    store = LakebaseStateStore(lambda: psycopg.connect(cfg.lakebase_dsn))
    store.ensure_schema()
    return store


def build_dependencies(cfg: Config):
    return AdoClient(cfg), _model_client(cfg), _store(cfg)


def parse_event(payload: dict):
    res = payload["resource"]
    repo = res["repository"]
    return (
        repo["project"]["name"],
        repo["id"],
        int(res["pullRequestId"]),
        res["lastMergeSourceCommit"]["commitId"],
    )


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/api/webhook", status_code=202)
async def webhook(request: Request, background: BackgroundTasks,
                  x_review_secret: str = Header(default="")):
    if x_review_secret != cfg.webhook_secret:
        raise HTTPException(status_code=401, detail="bad secret")
    payload = await request.json()
    try:
        project, repo_id, pr_id, head_sha = parse_event(payload)
    except (KeyError, TypeError):
        raise HTTPException(status_code=400, detail="unrecognized event payload")

    ado, model_client, store = build_dependencies(cfg)
    background.add_task(run_review, ado, model_client, store, cfg,
                        project=project, repo_id=repo_id,
                        pr_id=pr_id, head_sha=head_sha)
    return {"status": "accepted", "pullRequestId": pr_id}
