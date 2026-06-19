import base64

import responses

from config import Config
from ado_client import AdoClient, _auth_header

ENV = {
    "ADO_ORG_URL": "https://dev.azure.com/acme",
    "ADO_PAT": "pat",
    "WEBHOOK_SECRET": "s",
    "MODEL_ENDPOINT": "m",
}


def _client():
    return AdoClient(Config.from_env(ENV))


def test_auth_header_is_basic_base64_of_colon_pat():
    h = _auth_header("pat")
    assert h["Authorization"] == "Basic " + base64.b64encode(b":pat").decode()


@responses.activate
def test_get_pull_request_parses_fields():
    url = ("https://dev.azure.com/acme/proj/_apis/git/repositories/repo/"
           "pullRequests/7")
    responses.add(
        responses.GET, url,
        json={"pullRequestId": 7, "title": "Fix bug",
              "lastMergeSourceCommit": {"commitId": "deadbeef"}},
        status=200,
    )
    pr = _client().get_pull_request("proj", "repo", 7)
    assert pr.pr_id == 7
    assert pr.head_sha == "deadbeef"
    assert pr.title == "Fix bug"
    assert "api-version=7.1" in responses.calls[0].request.url


@responses.activate
def test_get_changed_files_maps_change_types():
    iters = ("https://dev.azure.com/acme/proj/_apis/git/repositories/repo/"
             "pullRequests/7/iterations")
    responses.add(responses.GET, iters,
                  json={"value": [{"id": 1}, {"id": 2}]}, status=200)
    changes = ("https://dev.azure.com/acme/proj/_apis/git/repositories/repo/"
               "pullRequests/7/iterations/2/changes")
    responses.add(
        responses.GET, changes,
        json={"changeEntries": [
            {"item": {"path": "/src/a.py"}, "changeType": "edit"},
            {"item": {"path": "/src/b.py"}, "changeType": "add"},
        ]},
        status=200,
    )
    files = _client().get_changed_files("proj", "repo", 7)
    assert [f.path for f in files] == ["src/a.py", "src/b.py"]
    assert [f.change_type for f in files] == ["edit", "add"]


@responses.activate
def test_get_file_content_returns_text():
    url = ("https://dev.azure.com/acme/proj/_apis/git/repositories/repo/items")
    responses.add(responses.GET, url, body="print('hi')\n", status=200)
    content = _client().get_file_content("proj", "repo", "src/a.py", "deadbeef")
    assert content == "print('hi')\n"
