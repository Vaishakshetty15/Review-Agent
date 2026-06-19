from __future__ import annotations

from dataclasses import dataclass

from ado_client import ChangedFile
from config import Config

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


def build_messages(manifest: str, chunk: Chunk) -> list[dict]:
    user = (f"{manifest}\n\n=== FOCUS FILE: {chunk.path} "
            f"({chunk.mode}) ===\n{chunk.content}")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
