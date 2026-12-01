"""Resume text extraction, PDPA PII redaction, and Singapore ICT skill scanner."""

from __future__ import annotations

import zlib
import xml.etree.ElementTree as ET
import io
import re
import zipfile
from typing import Any

MAX_RESUME_BYTES = 1_000_000
MAX_DOCX_XML_BYTES = 3_000_000
MAX_EXTRACTED_TEXT_CHARS = 200_000
MAX_DOCX_MEMBERS = 512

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
EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])"
    r"[A-Za-z0-9._%+-]{1,64}"
    r"@[A-Za-z0-9.-]{1,253}"
    r"\.[A-Za-z]{2,63}\b"
)



def extract_text_from_bytes(filename: str, raw: bytes) -> str:
    """Extract bounded text from supported resume formats."""

    if not isinstance(raw, bytes):
        raise ValueError("Invalid resume content")

    if not 0 < len(raw) <= MAX_RESUME_BYTES:
        raise ValueError("Resume must be under 1 MB")

    lower = filename.lower()

    if lower.endswith(".docx"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                members = zf.infolist()

                if len(members) > MAX_DOCX_MEMBERS:
                    raise ValueError("Too many document entries")

                documents = [
                    item for item in members
                    if item.filename == "word/document.xml"
                ]

                if len(documents) != 1:
                    raise ValueError("Invalid DOCX document structure")

                info = documents[0]

                if info.file_size > MAX_DOCX_XML_BYTES:
                    raise ValueError("Document too large")

                if info.flag_bits & 1:
                    raise ValueError("Encrypted documents are not supported")

                if info.compress_type not in (
                    zipfile.ZIP_STORED,
                    zipfile.ZIP_DEFLATED,
                ):
                    raise ValueError("Unsupported document compression")

                with zf.open(info) as document:
                    xml_bytes = document.read(MAX_DOCX_XML_BYTES + 1)

                if len(xml_bytes) > MAX_DOCX_XML_BYTES:
                    raise ValueError("Document too large")

            xml_text = xml_bytes.decode("utf-8-sig")

            if "\x00" in xml_text:
                raise ValueError("Unsupported document encoding")

            if "<!DOCTYPE" in xml_text or "<!ENTITY" in xml_text:
                raise ValueError("Unsupported XML declaration")

            root = ET.fromstring(xml_text)

            namespaces = (
                "http://schemas.openxmlformats.org/"
                "wordprocessingml/2006/main",
                "http://purl.oclc.org/ooxml/wordprocessingml/main",
            )

            if root.tag not in {
                f"{{{ns}}}document" for ns in namespaces
            }:
                raise ValueError("Invalid DOCX document structure")

            text_tags = {f"{{{ns}}}t" for ns in namespaces}

            text = " ".join(
                element.text or ""
                for element in root.iter()
                if element.tag in text_tags
            )

        except (
            zipfile.BadZipFile,
            KeyError,
            RuntimeError,
            NotImplementedError,
            OSError,
            EOFError,
            zlib.error,
            UnicodeError,
            ET.ParseError,
        ):
            raise ValueError("Invalid or unsupported DOCX file") from None

    elif lower.endswith(".pdf"):
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file signature")

        if not raw.rstrip().endswith(b"%%EOF"):
            raise ValueError("Incomplete or unsupported PDF file")

        # Basic extraction only.
        # No embedded stream decompression or execution.
        decoded = raw.decode("latin-1")

        pieces = re.findall(
            r"[A-Za-z0-9][A-Za-z0-9\s.,:/+#@_-]{3,}",
            decoded,
        )

        text = " ".join(pieces)

    elif lower.endswith((".txt", ".md")):
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeError:
            raise ValueError(
                "Resume must contain valid UTF-8 text"
            ) from None

        if "\x00" in text:
            raise ValueError("Invalid text resume")

    else:
        raise ValueError("Unsupported resume file format")

    if len(text) > MAX_EXTRACTED_TEXT_CHARS:
        raise ValueError("Extracted resume text is too large")

    text = re.sub(r"\s+", " ", text).strip()

    if not text:
        raise ValueError("No readable text found")

    return text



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
