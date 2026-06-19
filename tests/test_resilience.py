from config import Config
from ado_client import ChangedFile
from models import Finding, ReviewResult
from state_store import InMemoryStateStore
import orchestrator
import reviewer

CFG = Config.from_env({"ADO_ORG_URL": "u", "ADO_PAT": "p",
                       "WEBHOOK_SECRET": "s", "MODEL_ENDPOINT": "m"})


class _Msg:
    def __init__(self, c): self.message = type("M", (), {"content": c})
class _Resp:
    def __init__(self, c): self.choices = [_Msg(c)]


class FlakyClient:
    """Raises `fail_times` then returns a valid review."""
    def __init__(self, fail_times): self.fail_times = fail_times; self.n = 0
    @property
    def chat(self): return self
    @property
    def completions(self): return self
    def create(self, **kw):
        self.n += 1
        if self.n <= self.fail_times:
            raise RuntimeError("503 transient")
        return _Resp('{"summary":"ok","verdict":"comment","findings":[]}')


class FakeAdo:
    def __init__(self): self.summary_calls = []; self.inline_calls = []; self._t = 0
    def get_base_sha(self, *a): return "basesha"
    def get_changed_files(self, *a): return [ChangedFile("a.py", "edit", 0)]
    def get_file_content(self, project, repo_id, path, sha):
        # base != head so changed lines is non-empty and includes line 2
        return "l1\nl3" if sha == "basesha" else "l1\nNEW\nl3"
    def post_summary_thread(self, *a): self.summary_calls.append(a[-1]); self._t += 1; return self._t
    def post_inline_thread(self, *a): self.inline_calls.append(a); self._t += 1; return self._t


def test_review_chunk_retries_transient_then_succeeds():
    client = FlakyClient(fail_times=2)
    rr = reviewer.review_chunk(client, "m", 8000, "MAN",
                               reviewer.Chunk("a.py", "code", "whole_file"),
                               max_retries=2, sleep=lambda _s: None)
    assert rr.verdict == "comment"
    assert client.n == 3  # 2 failures + 1 success


def test_run_review_releases_claim_when_all_files_fail(monkeypatch):
    def boom(*a, **k): raise RuntimeError("model down")
    monkeypatch.setattr(orchestrator, "review_chunk", boom)
    ado, store = FakeAdo(), InMemoryStateStore()
    orchestrator.run_review(ado, object(), store, CFG, project="p", repo_id="r",
                            pr_id=7, head_sha="sha")
    assert store.claim_review(7, "sha") is True       # claim was released -> reclaimable
    assert "unavailable" in ado.summary_calls[0].lower()
    assert ado.inline_calls == []


def test_run_review_skips_one_failed_file_continues_others(monkeypatch):
    files = [ChangedFile("a.py", "edit", 5), ChangedFile("b.py", "edit", 5)]
    monkeypatch.setattr(FakeAdo, "get_changed_files", lambda self, *a: files)
    calls = {"n": 0}
    def sometimes(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("file a blew up")
        return ReviewResult("ok", "comment",
                            [Finding("b.py", 2, "low", "style", "nit", None)])
    monkeypatch.setattr(orchestrator, "review_chunk", sometimes)
    ado, store = FakeAdo(), InMemoryStateStore()
    orchestrator.run_review(ado, object(), store, CFG, project="p", repo_id="r",
                            pr_id=8, head_sha="sha2")
    assert ado.inline_calls and ado.inline_calls[0][3] == "b.py"  # b reviewed
    assert store.claim_review(8, "sha2") is False                 # completed, not released


class _BoomSummaryAdo(FakeAdo):
    """FakeAdo whose post_summary_thread raises after a successful file review."""
    def post_summary_thread(self, *a):
        raise RuntimeError("ADO summary thread failed")


def test_run_review_releases_claim_on_partial_failure_after_file_success(monkeypatch):
    """Claim must be released when a late step (post_summary_thread) raises
    after at least one file review succeeded, so a retry can re-claim."""
    monkeypatch.setattr(
        orchestrator, "review_chunk",
        lambda *a, **k: ReviewResult(
            "ok", "comment",
            [Finding("a.py", 2, "low", "style", "nit", None)]
        ),
    )
    store = InMemoryStateStore()
    ado = _BoomSummaryAdo()
    import pytest
    with pytest.raises(RuntimeError, match="ADO summary thread failed"):
        orchestrator.run_review(ado, object(), store, CFG, project="p", repo_id="r",
                                pr_id=9, head_sha="sha3")
    # Claim must have been released so a retry can proceed
    assert store.claim_review(9, "sha3") is True
