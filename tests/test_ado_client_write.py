import json

import responses

from config import Config
from ado_client import AdoClient

ENV = {"ADO_ORG_URL": "https://dev.azure.com/acme", "ADO_PAT": "pat",
       "WEBHOOK_SECRET": "s", "MODEL_ENDPOINT": "m"}


def _client():
    return AdoClient(Config.from_env(ENV))


THREADS = ("https://dev.azure.com/acme/proj/_apis/git/repositories/repo/"
           "pullRequests/7/threads")


@responses.activate
def test_post_summary_thread_sends_comment_and_returns_id():
    responses.add(responses.POST, THREADS, json={"id": 55}, status=200)
    tid = _client().post_summary_thread("proj", "repo", 7, "## Review")
    assert tid == 55
    body = json.loads(responses.calls[0].request.body)
    assert body["comments"][0]["content"] == "## Review"
    assert body["status"] == "active"
    assert "threadContext" not in body  # summary is not anchored


@responses.activate
def test_post_inline_thread_anchors_to_right_file():
    responses.add(responses.POST, THREADS, json={"id": 77}, status=200)
    tid = _client().post_inline_thread("proj", "repo", 7, "src/a.py", 42, "issue")
    assert tid == 77
    body = json.loads(responses.calls[0].request.body)
    ctx = body["threadContext"]
    assert ctx["filePath"] == "/src/a.py"
    assert ctx["rightFileStart"]["line"] == 42
    assert ctx["rightFileEnd"]["line"] == 42
