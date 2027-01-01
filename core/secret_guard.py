"""Secret detection and redaction helpers for Agent Society."""

from __future__ import annotations

import re
from pathlib import Path

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("slack_token", re.compile(r"xox[pboa]-[A-Za-z0-9-]{10,}"), "[REDACTED_SLACK_TOKEN]"),
    ("google_oauth_secret", re.compile(r"GOCSPX-[A-Za-z0-9_-]{10,}"), "[REDACTED_GOOGLE_SECRET]"),
    ("google_refresh_token", re.compile(r"1//[0-9A-Za-z_-]{15,}"), "[REDACTED_GOOGLE_REFRESH]"),
    ("google_access_token", re.compile(r"ya29\.[0-9A-Za-z_-]{15,}"), "[REDACTED_GOOGLE_ACCESS_TOKEN]"),
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[REDACTED_GOOGLE_API_KEY]"),
    ("github_token", re.compile(r"gh[opusr]_[A-Za-z0-9_]{16,}"), "[REDACTED_GITHUB_TOKEN]"),
    ("openai_or_anthropic_key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"), "[REDACTED_LLM_KEY]"),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    ("pat_token", re.compile(r"\b[a-z0-9]{2,8}_pat_[A-Za-z0-9_-]{10,}"), "[REDACTED_PAT_TOKEN]"),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (
        "inline_credential",
        re.compile(r"(?i)\b(?:api[_-]?key|client[_-]?secret|access[_-]?token|password)\b\s*[:=]\s*['\"]?[A-Za-z0-9_./+=-]{12,}['\"]?"),
        "[REDACTED_INLINE_CREDENTIAL]",
    ),
)


def redact(text: str) -> str:
    """Scrub known secret/token patterns from text before indexing or handover."""
    cleaned = text
    for _, pattern, replacement in SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def find_secret_matches(text: str) -> list[str]:
    """Return pattern labels matched inside text without exposing secret values."""
    hits: list[str] = []
    for label, pattern, _ in SECRET_PATTERNS:
        if pattern.search(text):
            hits.append(label)
    return hits


def scan_tree_for_secrets(
    root: Path,
    ignore_dirs: set[str] | None = None,
    ignore_files: set[str] | None = None,
) -> list[tuple[str, list[str]]]:
    """Scan UTF-8 text files under root and return relative paths with secret pattern hits."""
    skip_dirs = ignore_dirs or {".git", "__pycache__", ".pytest_cache", ".codex", ".agents"}
    skip_files = ignore_files or set()
    findings: list[tuple[str, list[str]]] = []
    for p in sorted(root.rglob("*")):
        if any(part in skip_dirs for part in p.parts) or not p.is_file():
            continue
        if p.name in skip_files:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        hits = find_secret_matches(text)
        if hits:
            findings.append((str(p.relative_to(root)), hits))
    return findings
