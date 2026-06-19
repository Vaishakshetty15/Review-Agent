from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from ado_client import ChangedFile
from config import Config
from models import ReviewResult

SYSTEM_PROMPT = """You are a senior software engineer reviewing a pull request.
The codebase is polyglot (Java/AEM, JavaScript/TypeScript, React, Node, Python,
Azure Pipelines YAML). Review the changed code for correctness, security,
performance, and maintainability. Apply this security checklist where relevant:
injection (SQL/command/LDAP), broken authorization, hardcoded secrets,
cross-site scripting (including AEM HTL/JSP sinks), SSRF, unsafe deserialization,
and CI/pipeline misconfiguration.

You are shown a MANIFEST of every changed file in the PR, then the content of ONE
file to focus on. Only report issues in the focus file. Be specific and actionable;
do not invent issues. Respond ONLY with a JSON object matching this schema:
{"summary": str, "verdict": "approve|comment|request_changes",
 "findings": [{"file": str, "line": int,
   "severity": "critical|high|medium|low|info",
   "category": "security|correctness|performance|maintainability|style",
   "message": str, "suggestion": str|null}]}"""


@dataclass
class Chunk:
    path: str
    content: str
    mode: str  # "whole_file" | "expanded_diff"


def build_manifest(files: list[ChangedFile]) -> str:
    lines = ["Changed files in this PR:"]
    for f in files:
        lines.append(f"- {f.path} ({f.change_type})")
    return "\n".join(lines)


def select_context(file: ChangedFile, whole_file_text: str, diff_text: str,
                   cfg: Config) -> Chunk:
    if file.lines_changed <= cfg.whole_file_max_lines:
        return Chunk(path=file.path, content=whole_file_text, mode="whole_file")
    return Chunk(path=file.path, content=diff_text, mode="expanded_diff")


def build_messages(manifest: str, chunk: Chunk, changed_lines=None) -> list[dict]:
    user = (f"{manifest}\n\n=== FOCUS FILE: {chunk.path} "
            f"({chunk.mode}) ===\n{chunk.content}")
    if changed_lines:
        nums = ", ".join(str(n) for n in sorted(changed_lines))
        user += ("\n\n=== CHANGED LINES ===\n"
                 "Only report findings whose line is one of these changed line "
                 f"numbers; ignore issues on unchanged lines: {nums}")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)

_REPAIR_PROMPT = ("Your previous response was not valid JSON matching the required "
                  "schema. Respond again with ONLY the JSON object, no prose, no "
                  "code fences.")


def parse_review(text: str) -> ReviewResult:
    match = _JSON_RE.search(text)
    if not match:
        raise ValueError("no JSON object found in model response")
    return ReviewResult.from_dict(json.loads(match.group(0)))


def review_chunk(client, model_endpoint: str, max_tokens: int,
                 manifest: str, chunk: Chunk, *, changed_lines=None,
                 max_retries: int = 2, sleep=time.sleep) -> ReviewResult:
    messages = build_messages(manifest, chunk, changed_lines)

    def _create(msgs):
        last_exc = None
        for attempt in range(max_retries + 1):
            try:
                return client.chat.completions.create(
                    model=model_endpoint, messages=msgs, max_tokens=max_tokens,
                )
            except Exception as exc:  # transient API/network error
                last_exc = exc
                if attempt < max_retries:
                    sleep(2 ** attempt)
        raise last_exc

    resp = _create(messages)
    text = resp.choices[0].message.content
    try:
        return parse_review(text)
    except ValueError:
        repair = messages + [
            {"role": "assistant", "content": text},
            {"role": "user", "content": _REPAIR_PROMPT},
        ]
        return parse_review(_create(repair).choices[0].message.content)
