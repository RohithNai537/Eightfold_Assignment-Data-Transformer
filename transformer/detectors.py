"""
transformer/detectors.py
Detect source type from file path, content, or URL.
"""

import os
import re
from enum import Enum, auto


class SourceType(Enum):
    CSV = auto()
    ATS_JSON = auto()
    GITHUB_URL = auto()
    LINKEDIN_URL = auto()
    RESUME_TEXT = auto()
    RECRUITER_NOTES = auto()
    UNKNOWN = auto()


def detect_source_type(source: str) -> SourceType:
    """
    Detect source type from a file path, URL, or raw string.

    Detection rules (in priority order):
    1. GitHub URL pattern  → GITHUB_URL
    2. .csv extension      → CSV
    3. .json extension     → ATS_JSON
    4. .txt with keywords  → RECRUITER_NOTES or RESUME_TEXT
    5. .pdf / .docx        → RESUME_TEXT
    6. Fallback            → UNKNOWN
    """
    if not source:
        return SourceType.UNKNOWN

    s = source.strip()

    # 1. GitHub URL
    if re.match(r"https?://(www\.)?github\.com/[\w\-]+/?$", s, re.IGNORECASE):
        return SourceType.GITHUB_URL
    if "github.com" in s.lower() and s.startswith("http"):
        return SourceType.GITHUB_URL

    # 2. LinkedIn URL
    if re.match(r"https?://(www\.)?linkedin\.com/in/[\w\-]+/?$", s, re.IGNORECASE):
        return SourceType.LINKEDIN_URL
    if "linkedin.com" in s.lower() and s.startswith("http"):
        return SourceType.LINKEDIN_URL

    ext = os.path.splitext(s)[1].lower()

    # 2. CSV
    if ext == ".csv":
        return SourceType.CSV

    # 3. JSON → treat as ATS blob
    if ext == ".json":
        return SourceType.ATS_JSON

    # 4-5. Text files
    if ext in (".txt", ".pdf", ".docx", ".doc"):
        basename = os.path.basename(s).lower()
        recruiter_keywords = {"note", "notes", "recruiter", "comment", "feedback", "remark"}
        if any(kw in basename for kw in recruiter_keywords):
            return SourceType.RECRUITER_NOTES
        return SourceType.RESUME_TEXT

    return SourceType.UNKNOWN


def detect_from_content(content: str) -> SourceType:
    """
    Fallback: detect source type from raw string content.
    Used when no file extension is available.
    """
    content = content.strip()

    # JSON content
    if content.startswith("{") or content.startswith("["):
        return SourceType.ATS_JSON

    # GitHub URL
    if re.match(r"https?://(www\.)?github\.com/[\w\-]+", content):
        return SourceType.GITHUB_URL

    # CSV: first line has comma-separated headers
    first_line = content.split("\n")[0]
    if first_line.count(",") >= 3:
        return SourceType.CSV

    # Recruiter notes: short, note-like
    word_count = len(content.split())
    if word_count < 150:
        return SourceType.RECRUITER_NOTES

    return SourceType.RESUME_TEXT
