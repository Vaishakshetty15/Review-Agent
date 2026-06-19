import pytest

from reviewer import parse_review, review_chunk, Chunk


class _Msg:
    def __init__(self, content): self.message = type("M", (), {"content": content})


class _Resp:
    def __init__(self, content): self.choices = [_Msg(content)]


class FakeClient:
    """Records calls; returns queued responses in order."""
    def __init__(self, responses): self._responses = list(responses); self.calls = []
    @property
    def chat(self): return self
    @property
    def completions(self): return self
    def create(self, **kw):
        self.calls.append(kw)
        return _Resp(self._responses.pop(0))


GOOD = '{"summary":"ok","verdict":"comment","findings":[]}'


def test_parse_review_handles_code_fences():
    rr = parse_review("```json\n" + GOOD + "\n```")
    assert rr.verdict == "comment"


def test_parse_review_raises_without_json():
    with pytest.raises(ValueError):
        parse_review("no json here")


def test_review_chunk_passes_max_tokens_and_endpoint():
    client = FakeClient([GOOD])
    chunk = Chunk("a.py", "code", "whole_file")
    review_chunk(client, "databricks-claude-sonnet-4-6", 8000, "MAN", chunk)
    assert client.calls[0]["model"] == "databricks-claude-sonnet-4-6"
    assert client.calls[0]["max_tokens"] == 8000


def test_review_chunk_repairs_invalid_json_once():
    client = FakeClient(["garbage", GOOD])  # first bad, repair good
    chunk = Chunk("a.py", "code", "whole_file")
    rr = review_chunk(client, "m", 8000, "MAN", chunk)
    assert rr.verdict == "comment"
    assert len(client.calls) == 2  # original + one repair
