from __future__ import annotations

import base64
from dataclasses import dataclass

import requests

from config import Config

API_VERSION = "7.1"


def _auth_header(pat: str) -> dict:
    token = base64.b64encode(f":{pat}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


@dataclass
class ChangedFile:
    path: str
    change_type: str
    lines_changed: int = 0


@dataclass
class PullRequest:
    pr_id: int
    repo_id: str
    project: str
    head_sha: str
    title: str


class AdoClient:
    def __init__(self, cfg: Config, session: requests.Session | None = None) -> None:
        self._cfg = cfg
        self._http = session or requests.Session()
        self._http.headers.update(_auth_header(cfg.ado_pat))

    def _base(self, project: str, repo_id: str) -> str:
        return (f"{self._cfg.ado_org_url}/{project}/_apis/git/"
                f"repositories/{repo_id}")

    def _get(self, url: str, **params) -> requests.Response:
        params.setdefault("api-version", API_VERSION)
        resp = self._http.get(url, params=params, timeout=30)
        resp.raise_for_status()
        return resp

    def get_pull_request(self, project: str, repo_id: str, pr_id: int) -> PullRequest:
        url = f"{self._base(project, repo_id)}/pullRequests/{pr_id}"
        d = self._get(url).json()
        return PullRequest(
            pr_id=d["pullRequestId"],
            repo_id=repo_id,
            project=project,
            head_sha=d["lastMergeSourceCommit"]["commitId"],
            title=d.get("title", ""),
        )

    def get_changed_files(self, project: str, repo_id: str, pr_id: int) -> list[ChangedFile]:
        base = f"{self._base(project, repo_id)}/pullRequests/{pr_id}/iterations"
        iters = self._get(base).json()["value"]
        latest = max(i["id"] for i in iters)
        entries = self._get(f"{base}/{latest}/changes").json()["changeEntries"]
        files: list[ChangedFile] = []
        for e in entries:
            item = e.get("item", {})
            path = item.get("path", "")
            if not path or item.get("isFolder"):
                continue
            files.append(ChangedFile(path=path.lstrip("/"),
                                     change_type=e.get("changeType", "edit")))
        return files

    def get_base_sha(self, project: str, repo_id: str, pr_id: int) -> str:
        base = f"{self._base(project, repo_id)}/pullRequests/{pr_id}/iterations"
        iters = self._get(base).json()["value"]
        latest = max(iters, key=lambda i: i["id"])
        common = (latest.get("commonRefCommit") or {}).get("commitId")
        if common:
            return common
        pr = self._get(f"{self._base(project, repo_id)}/pullRequests/{pr_id}").json()
        return pr["lastMergeTargetCommit"]["commitId"]

    def get_file_content(self, project: str, repo_id: str, path: str, commit_sha: str) -> str:
        url = f"{self._base(project, repo_id)}/items"
        resp = self._get(
            url,
            path=path,
            **{"versionDescriptor.version": commit_sha,
               "versionDescriptor.versionType": "commit"},
        )
        return resp.text

    def _post(self, url: str, payload: dict) -> dict:
        resp = self._http.post(
            url, params={"api-version": API_VERSION}, json=payload, timeout=30
        )
        resp.raise_for_status()
        return resp.json()

    def post_summary_thread(self, project: str, repo_id: str, pr_id: int,
                            markdown: str) -> int:
        url = f"{self._base(project, repo_id)}/pullRequests/{pr_id}/threads"
        payload = {
            "comments": [{"parentCommentId": 0, "content": markdown, "commentType": "text"}],
            "status": "active",
        }
        return self._post(url, payload)["id"]

    def post_inline_thread(self, project: str, repo_id: str, pr_id: int,
                           path: str, line: int, markdown: str) -> int:
        url = f"{self._base(project, repo_id)}/pullRequests/{pr_id}/threads"
        file_path = path if path.startswith("/") else f"/{path}"
        payload = {
            "comments": [{"parentCommentId": 0, "content": markdown, "commentType": "text"}],
            "status": "active",
            "threadContext": {
                "filePath": file_path,
                "rightFileStart": {"line": line, "offset": 1},
                "rightFileEnd": {"line": line, "offset": 1},
            },
        }
        return self._post(url, payload)["id"]
