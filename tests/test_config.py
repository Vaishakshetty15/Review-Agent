from config import Config, should_skip


BASE_ENV = {
    "ADO_ORG_URL": "https://dev.azure.com/acme",
    "ADO_PAT": "pat-token",
    "WEBHOOK_SECRET": "shh",
    "MODEL_ENDPOINT": "databricks-claude-sonnet-4-6",
}


def test_from_env_reads_required_and_defaults():
    cfg = Config.from_env(BASE_ENV)
    assert cfg.ado_org_url == "https://dev.azure.com/acme"
    assert cfg.ado_pat == "pat-token"
    assert cfg.model_endpoint == "databricks-claude-sonnet-4-6"
    # documented defaults from the spec
    assert cfg.max_output_tokens == 8000
    assert cfg.single_shot_max_lines == 1500
    assert cfg.max_review_lines == 6000
    assert cfg.max_review_files == 40
    assert cfg.large_file_lines == 800
    assert cfg.diff_context_lines == 30


def test_from_env_missing_required_raises():
    import pytest
    with pytest.raises(KeyError):
        Config.from_env({"ADO_ORG_URL": "x"})


def test_overrides_parse_as_int():
    env = {**BASE_ENV, "MAX_REVIEW_FILES": "10", "MAX_OUTPUT_TOKENS": "2000"}
    cfg = Config.from_env(env)
    assert cfg.max_review_files == 10
    assert cfg.max_output_tokens == 2000


def test_should_skip_matches_glob_patterns():
    patterns = ("*.lock", "**/package-lock.json", "**/*.min.js", "dist/**")
    assert should_skip("yarn.lock", patterns) is True
    assert should_skip("ui/package-lock.json", patterns) is True
    assert should_skip("ui/app.min.js", patterns) is True
    assert should_skip("dist/bundle.js", patterns) is True
    assert should_skip("src/app.py", patterns) is False
