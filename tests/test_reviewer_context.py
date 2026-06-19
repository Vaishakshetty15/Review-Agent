from config import Config
from ado_client import ChangedFile
from reviewer import build_manifest, select_context, build_messages, SYSTEM_PROMPT

CFG = Config.from_env({"ADO_ORG_URL": "u", "ADO_PAT": "p",
                       "WEBHOOK_SECRET": "s", "MODEL_ENDPOINT": "m",
                       "WHOLE_FILE_MAX_LINES": "400"})


def test_build_manifest_lists_paths_and_change_types():
    files = [ChangedFile("a.py", "edit", 10), ChangedFile("b.js", "add", 3)]
    m = build_manifest(files)
    assert "a.py" in m and "edit" in m
    assert "b.js" in m and "add" in m


def test_select_context_uses_whole_file_when_small():
    f = ChangedFile("a.py", "edit", lines_changed=50)
    chunk = select_context(f, whole_file_text="full", diff_text="diff", cfg=CFG)
    assert chunk.mode == "whole_file"
    assert chunk.content == "full"


def test_select_context_uses_expanded_diff_when_large():
    f = ChangedFile("big.py", "edit", lines_changed=900)
    chunk = select_context(f, whole_file_text="full", diff_text="diff", cfg=CFG)
    assert chunk.mode == "expanded_diff"
    assert chunk.content == "diff"


def test_build_messages_includes_system_manifest_and_content():
    msgs = build_messages("MANIFEST", select_context(
        ChangedFile("a.py", "edit", 5), "full", "diff", CFG))
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"] == SYSTEM_PROMPT
    assert "MANIFEST" in msgs[1]["content"]
    assert "full" in msgs[1]["content"]
