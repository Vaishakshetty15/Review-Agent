from config import Config
from ado_client import ChangedFile
from orchestrator import plan_review

CFG = Config.from_env({
    "ADO_ORG_URL": "u", "ADO_PAT": "p", "WEBHOOK_SECRET": "s", "MODEL_ENDPOINT": "m",
    "SINGLE_SHOT_MAX_LINES": "1500", "MAX_REVIEW_LINES": "6000", "MAX_REVIEW_FILES": "3",
})


def test_skip_patterns_filtered_out():
    files = [ChangedFile("yarn.lock", "edit", 500), ChangedFile("a.py", "edit", 10)]
    plan = plan_review(files, CFG)
    assert [f.path for f in plan.files] == ["a.py"]


def test_normal_tier_under_single_shot_threshold():
    files = [ChangedFile("a.py", "edit", 100)]
    assert plan_review(files, CFG).tier == "normal"


def test_large_tier_between_thresholds():
    files = [ChangedFile("a.py", "edit", 2000)]
    assert plan_review(files, CFG).tier == "large"


def test_too_large_truncates_to_file_cap_and_records_overflow():
    files = [ChangedFile(f"f{i}.py", "edit", 100) for i in range(5)]
    plan = plan_review(files, CFG)
    assert plan.tier == "too_large"
    assert len(plan.files) == 3            # MAX_REVIEW_FILES
    assert len(plan.skipped_overflow) == 2
