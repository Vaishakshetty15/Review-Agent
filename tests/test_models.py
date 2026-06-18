from models import Finding, ReviewResult, finding_hash, normalize_message


def _f(**kw):
    base = dict(file="a.py", line=10, severity="high",
                category="security", message="SQL injection", suggestion=None)
    base.update(kw)
    return Finding(**base)


def test_normalize_message_is_case_and_whitespace_insensitive():
    assert normalize_message("SQL   Injection\n") == normalize_message("sql injection")


def test_finding_hash_stable_across_cosmetic_wording():
    h1 = finding_hash(_f(message="SQL Injection"))
    h2 = finding_hash(_f(message="sql   injection"))
    assert h1 == h2


def test_finding_hash_differs_on_file_or_line():
    assert finding_hash(_f(file="a.py")) != finding_hash(_f(file="b.py"))
    assert finding_hash(_f(line=10)) != finding_hash(_f(line=11))


def test_review_result_from_dict_parses_findings():
    d = {
        "summary": "looks ok",
        "verdict": "comment",
        "findings": [
            {"file": "a.py", "line": 3, "severity": "low",
             "category": "style", "message": "rename", "suggestion": "x"}
        ],
    }
    rr = ReviewResult.from_dict(d)
    assert rr.verdict == "comment"
    assert rr.findings[0].file == "a.py"
    assert rr.findings[0].suggestion == "x"


def test_review_result_from_dict_tolerates_missing_suggestion():
    d = {"summary": "s", "verdict": "approve",
         "findings": [{"file": "a.py", "line": 1, "severity": "info",
                       "category": "style", "message": "m"}]}
    rr = ReviewResult.from_dict(d)
    assert rr.findings[0].suggestion is None
