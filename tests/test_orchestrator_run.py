from config import Config
from ado_client import ChangedFile, PullRequest
from models import Finding, ReviewResult
from state_store import InMemoryStateStore
from orchestrator import run_review, render_summary

CFG = Config.from_env({"ADO_ORG_URL": "u", "ADO_PAT": "p",
                       "WEBHOOK_SECRET": "s", "MODEL_ENDPOINT": "m"})


class FakeAdo:
    def __init__(self):
        self.summary_calls = []
        self.inline_calls = []
        self._tid = 0
    def get_changed_files(self, *a): return [ChangedFile("a.py", "edit", 5)]
    def get_file_content(self, *a, **k): return "code"
    def post_summary_thread(self, p, r, pr, md):
        self.summary_calls.append(md); self._tid += 1; return self._tid
    def post_inline_thread(self, p, r, pr, path, line, md):
        self.inline_calls.append((path, line, md)); self._tid += 1; return self._tid


def _result():
    return ReviewResult(summary="s", verdict="comment",
                        findings=[Finding("a.py", 3, "high", "security", "bad", None)])


def _model_client(monkeypatch, result):
    import orchestrator
    monkeypatch.setattr(orchestrator, "review_chunk",
                        lambda *a, **k: result)


def test_render_summary_notes_overflow():
    md = render_summary([_result()], [ChangedFile("big.py", "edit", 9000)])
    assert "big.py" in md
    assert "comment" in md.lower()


def test_run_review_posts_summary_and_inline(monkeypatch):
    _model_client(monkeypatch, _result())
    ado, store = FakeAdo(), InMemoryStateStore()
    run_review(ado, object(), store, CFG, project="p", repo_id="r",
               pr_id=7, head_sha="sha")
    assert len(ado.summary_calls) == 1
    assert ado.inline_calls[0][0] == "a.py"
    assert ado.inline_calls[0][1] == 3


def test_run_review_skips_when_already_claimed(monkeypatch):
    _model_client(monkeypatch, _result())
    ado, store = FakeAdo(), InMemoryStateStore()
    store.claim_review(7, "sha")  # pre-claimed
    run_review(ado, object(), store, CFG, project="p", repo_id="r",
               pr_id=7, head_sha="sha")
    assert ado.summary_calls == []   # nothing posted


def test_run_review_dedupes_already_posted(monkeypatch):
    _model_client(monkeypatch, _result())
    ado, store = FakeAdo(), InMemoryStateStore()
    store.record_posted(7, Finding("a.py", 3, "high", "security", "bad", None), 1)
    run_review(ado, object(), store, CFG, project="p", repo_id="r",
               pr_id=7, head_sha="sha")
    assert ado.inline_calls == []    # finding already posted -> skipped
