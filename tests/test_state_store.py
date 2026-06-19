from models import Finding
from state_store import InMemoryStateStore


def _f(line, msg="bad"):
    return Finding(file="a.py", line=line, severity="high",
                   category="security", message=msg, suggestion=None)


def test_claim_is_idempotent():
    s = InMemoryStateStore()
    assert s.claim_review(1, "abc") is True
    assert s.claim_review(1, "abc") is False   # second claim loses
    assert s.claim_review(1, "def") is True    # new head commit -> new review


def test_release_allows_reclaim():
    s = InMemoryStateStore()
    assert s.claim_review(1, "abc") is True
    s.release_review(1, "abc")                 # failed review releases the claim
    assert s.claim_review(1, "abc") is True    # re-trigger can retry


def test_new_findings_filters_already_posted():
    s = InMemoryStateStore()
    f1, f2 = _f(1), _f(2)
    assert s.new_findings(1, [f1, f2]) == [f1, f2]
    s.record_posted(1, f1, thread_id=99)
    assert s.new_findings(1, [f1, f2]) == [f2]


def test_dedup_is_scoped_per_pr():
    s = InMemoryStateStore()
    f = _f(1)
    s.record_posted(1, f, thread_id=1)
    assert s.new_findings(2, [f]) == [f]  # different PR not deduped
