import responses

from config import Config
from ado_client import AdoClient

ENV = {"ADO_ORG_URL": "https://dev.azure.com/acme", "ADO_PAT": "pat",
       "WEBHOOK_SECRET": "s", "MODEL_ENDPOINT": "m"}


def _client():
    return AdoClient(Config.from_env(ENV))


ITERS = ("https://dev.azure.com/acme/proj/_apis/git/repositories/repo/"
         "pullRequests/7/iterations")
PR = ("https://dev.azure.com/acme/proj/_apis/git/repositories/repo/"
      "pullRequests/7")


@responses.activate
def test_get_base_sha_uses_latest_iteration_common_ref():
    responses.add(responses.GET, ITERS, json={"value": [
        {"id": 1, "commonRefCommit": {"commitId": "oldbase"}},
        {"id": 2, "commonRefCommit": {"commitId": "newbase"}},
    ]}, status=200)
    assert _client().get_base_sha("proj", "repo", 7) == "newbase"


@responses.activate
def test_get_base_sha_falls_back_to_pr_merge_target():
    responses.add(responses.GET, ITERS, json={"value": [{"id": 1}]}, status=200)
    responses.add(responses.GET, PR,
                  json={"lastMergeTargetCommit": {"commitId": "targettip"}}, status=200)
    assert _client().get_base_sha("proj", "repo", 7) == "targettip"
