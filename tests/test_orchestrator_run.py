import orchestrator
from config import Config
from ado_client import ChangedFile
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
    def get_base_sha(self, *a):
        return "basesha"
    def get_changed_files(self, *a):
        return [ChangedFile("a.py", "edit", 0)]
    def get_file_content(self, project, repo_id, path, sha):
        # base has 3 lines; head inserts a line at new-line 3 -> changed == {3}
        return "l1\nl2\nl4" if sha == "basesha" else "l1\nl2\nbad_line_3\nl4"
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


def test_run_review_drops_off_diff_findings(monkeypatch):
    from models import Finding, ReviewResult
    result = ReviewResult("s", "comment", [
        Finding("a.py", 3, "high", "security", "on-diff", None),
        Finding("a.py", 99, "high", "security", "off-diff", None),
    ])
    monkeypatch.setattr(orchestrator, "review_chunk", lambda *a, **k: result)
    ado, store = FakeAdo(), InMemoryStateStore()
    run_review(ado, object(), store, CFG, project="p", repo_id="r",
               pr_id=7, head_sha="sha")
    posted_lines = [c[1] for c in ado.inline_calls]
    assert posted_lines == [3]   # line 99 dropped (not a changed line)


def test_run_review_skips_file_with_no_changed_lines(monkeypatch):
    monkeypatch.setattr(orchestrator, "review_chunk", lambda *a, **k: _result())
    class NoChangeAdo(FakeAdo):
        def get_file_content(self, project, repo_id, path, sha):
            return "same\ncontent"   # base == head -> changed == set()
    ado, store = NoChangeAdo(), InMemoryStateStore()
    run_review(ado, object(), store, CFG, project="p", repo_id="r",
               pr_id=7, head_sha="sha")
    assert ado.inline_calls == []
    assert store.claim_review(7, "sha") is False  # completed, not released
