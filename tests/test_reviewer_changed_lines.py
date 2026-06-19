from reviewer import build_messages, Chunk


def test_build_messages_lists_changed_lines_and_instruction():
    msgs = build_messages("MANIFEST", Chunk("a.py", "code", "whole_file"),
                          changed_lines={5, 2})
    user = msgs[1]["content"]
    assert "2, 5" in user                      # sorted, comma-joined
    assert "only" in user.lower() and "changed" in user.lower()


def test_build_messages_without_changed_lines_adds_no_restriction():
    msgs = build_messages("MANIFEST", Chunk("a.py", "code", "whole_file"))
    assert "CHANGED LINES" not in msgs[1]["content"]
