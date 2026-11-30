"""Resume text extraction, PDPA PII redaction, and Singapore ICT skill scanner."""

from __future__ import annotations

import io
import re
import zipfile
from typing import Any

# Canonical Singapore ICT / Workforce Skills Framework dictionary
KNOWN_SKILLS: list[tuple[str, str, list[str]]] = [
    ("Python", "core", [r"\bpython\b", r"\bflask\b", r"\bdjango\b"]),
    ("FastAPI", "core", [r"\bfastapi\b"]),
    ("SQL", "core", [r"\bsql\b", r"\bpostgresql\b", r"\bmysql\b", r"\bazure sql\b", r"\bsqlite\b"]),
    ("Data Analytics", "core", [r"\bdata analytics?\b", r"\bdata analysis\b", r"\btableau\b", r"\bpandas\b"]),
    ("Power BI", "core", [r"\bpower\s?bi\b"]),
    ("Product Analytics", "core", [r"\bproduct analytics?\b", r"\bcohort\b", r"\bfunnel\b"]),
    ("LLM / GenAI", "core", [r"\bllm\b", r"\bgenai\b", r"\bgenerative ai\b", r"\bopenai\b", r"\brag\b"]),
    ("Kubernetes", "cloud", [r"\bkubernetes\b", r"\bk8s\b", r"\baks\b"]),
    ("Docker", "cloud", [r"\bdocker\b", r"\bcontainer(?:s|ization)?\b"]),
    ("Azure", "cloud", [r"\bazure\b", r"\bmicrosoft azure\b", r"\bentra id\b"]),
    ("Terraform", "cloud", [r"\bterraform\b", r"\binfrastructure as code\b", r"\biac\b"]),
    ("CI/CD", "cloud", [r"\bci/?cd\b", r"\bgithub actions\b", r"\bazure devops\b", r"\bjenkins\b"]),
    ("Cloud Security", "cloud", [r"\bcloud security\b", r"\bdevsecops\b", r"\bzero[- ]trust\b", r"\bmas trm\b", r"\bwaf\b"]),
    ("Stakeholder Alignment", "soft", [r"\bstakeholder\b", r"\bcross[- ]functional\b", r"\bclient presentation\b"]),
]

NRIC_RE = re.compile(r"\b[STFGM]\d{7}[A-Z]\b", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+65[\s-]?)?[689]\d{3}[\s-]?\d{4}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def extract_text_from_bytes(filename: str, raw: bytes) -> str:
    """Safely extract readable text from .txt, .md, .docx, or basic .pdf files."""
    lower = filename.lower()
    if lower.endswith(".docx"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                xml_bytes = zf.read("word/document.xml")
            text = re.sub(r"<[^>]+>", " ", xml_bytes.decode("utf-8", errors="ignore"))
            return re.sub(r"\s+", " ", text).strip()
        except Exception:
            pass
    if lower.endswith(".pdf"):
        # Extract readable ASCII / UTF-8 text chunks from PDF stream safely
        decoded = raw.decode("latin-1", errors="ignore")
        pieces = re.findall(r"[A-Za-z0-9][A-Za-z0-9\s.,:/+#@_-]{3,}", decoded)
        return " ".join(pieces)
    return raw.decode("utf-8", errors="ignore")


def redact_pdpa_pii(text: str) -> tuple[str, int]:
    """Redact Singapore NRIC/FIN, phone numbers, and emails for PDPA compliance."""
    count = 0

    def _sub(pattern: re.Pattern[str], repl: str, src: str) -> str:
        nonlocal count
        out, n = pattern.subn(repl, src)
        count += n
        return out

    cleaned = _sub(NRIC_RE, "[NRIC-REDACTED]", text)
    cleaned = _sub(PHONE_RE, "[SG-PHONE-REDACTED]", cleaned)
    cleaned = _sub(EMAIL_RE, "[EMAIL-REDACTED]", cleaned)
    return cleaned, count


def scan_resume_text(filename: str, text: str) -> dict[str, Any]:
    """Scan text for Singapore ICT skills and return PDPA-redacted summary."""
    cleaned, pii_count = redact_pdpa_pii(text)
    lower = cleaned.lower()
    found: list[dict[str, str]] = []
    for canonical, cat, patterns in KNOWN_SKILLS:
        if any(re.search(pat, lower) for pat in patterns):
            found.append({"name": canonical, "tier": "evidenced", "category": cat})

    snippet = re.sub(r"\s+", " ", cleaned).strip()[:320]
    return {
        "filename": filename,
        "extracted_skills": found,
        "pii_redacted_count": pii_count,
        "preview": snippet,
    }
