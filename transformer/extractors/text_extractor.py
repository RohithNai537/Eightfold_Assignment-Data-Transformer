"""
transformer/extractors/text_extractor.py

Extracts candidate details from unstructured free text (Resumes or Recruiter Notes).
Processes PDF/DOCX/TXT files (using standard libraries if available, falling back to text parsing).
Uses robust Regex and keyword heuristic heuristics to parse fields:
- Name (first line or headline patterns)
- Email addresses
- Phone numbers
- Hyperlinks (LinkedIn, GitHub)
- Skills (extracted by matching text against known keywords)
- Years of Experience (heuristic regex)
- Experience & Education blocks (keyword lines)
"""

import os
import re
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# Try optional imports for PDF/DOCX support
# Supports both the modern 'pypdf' and legacy 'PyPDF2' package names
try:
    import pypdf
    _PYPDF_AVAILABLE = True
except ImportError:
    try:
        import PyPDF2 as pypdf  # PyPDF2 ≥ 3.x has the same PdfReader API
        _PYPDF_AVAILABLE = True
    except ImportError:
        _PYPDF_AVAILABLE = False

try:
    import docx
    _DOCX_AVAILABLE = True
except ImportError:
    _DOCX_AVAILABLE = False


class TextExtractor:
    """
    Parses unstructured text documents (Resumes, notes) using regex and heuristics.
    """

    def __init__(self, canonical_skills_keys: List[str] = None):
        """
        Args:
            canonical_skills_keys: Optional list of skill names to search for.
        """
        # A list of keywords we want to scan for in text
        self.skills_to_search = canonical_skills_keys or [
            "python", "javascript", "typescript", "java", "c++", "c#", "go", "golang", 
            "rust", "ruby", "rails", "php", "sql", "postgresql", "mysql", "mongodb", "redis", 
            "react", "angular", "vue", "node", "django", "flask", "fastapi", "docker", "kubernetes", 
            "aws", "gcp", "azure", "terraform", "git", "linux", "machine learning", "deep learning", 
            "pytorch", "tensorflow", "nlp", "html", "css", "spark", "hadoop", "kafka"
        ]

    def extract(self, content_or_path: str) -> List[Dict[str, Any]]:
        """
        Extracts candidate data from text content or files (.txt, .pdf, .docx).
        """
        content = ""
        filename = "raw_input"

        # Determine if input is a file path
        if "\n" not in content_or_path and len(content_or_path) < 255:
            if os.path.isfile(content_or_path):
                filename = os.path.basename(content_or_path)
                ext = os.path.splitext(content_or_path)[1].lower()
                
                if ext == ".pdf":
                    content = self._read_pdf(content_or_path)
                elif ext in (".docx", ".doc"):
                    content = self._read_docx(content_or_path)
                else:
                    # Treat as TXT
                    try:
                        with open(content_or_path, mode="r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                    except Exception as e:
                        logger.error(f"Failed to read TXT file {content_or_path}: {e}")
                        return []
            else:
                content = content_or_path
        else:
            content = content_or_path

        if not content.strip():
            return []

        return [self._parse_unstructured_text(content, filename)]

    def _read_pdf(self, path: str) -> str:
        """Read PDF file text."""
        if _PYPDF_AVAILABLE:
            try:
                reader = pypdf.PdfReader(path)
                text = []
                for page in reader.pages:
                    t = page.extract_text()
                    if t:
                        text.append(t)
                return "\n".join(text)
            except Exception as e:
                logger.error(f"Failed to parse PDF {path} with pypdf: {e}")
        
        # Fallback if no library or fails
        logger.warning(f"pypdf library not available or failed. Reading PDF as raw binary-text lookup.")
        try:
            with open(path, "rb") as f:
                raw = f.read()
                # Extremely primitive fallback to extract ASCII characters
                return "".join(chr(c) if 32 <= c <= 126 or c in (10, 13) else " " for c in raw)
        except Exception:
            return ""

    def _read_docx(self, path: str) -> str:
        """Read DOCX file text."""
        if _DOCX_AVAILABLE:
            try:
                doc = docx.Document(path)
                return "\n".join([p.text for p in doc.paragraphs])
            except Exception as e:
                logger.error(f"Failed to parse DOCX {path}: {e}")
        return ""

    def _parse_unstructured_text(self, text: str, filename: str) -> Dict[str, Any]:
        """
        Core heuristic engine that parses unstructured text for candidate entities.
        """
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        
        # --- Email Extraction ---
        email_pattern = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9\-.]*[a-zA-Z0-9\-]"
        emails = [e.rstrip(".") for e in re.findall(email_pattern, text)]
        emails = list(set(emails))

        # --- Phone Extraction ---
        # Look for general international/local phone number shapes
        phone_pattern = r"\+?\d[\d\-\(\)\s]{8,18}\d"
        raw_phones = re.findall(phone_pattern, text)
        phones = []
        for p in raw_phones:
            # Quick check to filter out year ranges or zip codes
            digits_count = sum(c.isdigit() for c in p)
            if 9 <= digits_count <= 15:
                phones.append(p.strip())
        phones = list(set(phones))

        # --- Name Extraction ---
        full_name = None
        # Heuristic 1: The first non-empty line of a resume is often the name
        if lines:
            first_line = lines[0]
            if len(first_line.split()) <= 4 and not any(c in first_line for c in ["@", ":", "/", "\\"]):
                full_name = first_line

        # Heuristic 2: Look for "Name: John Doe" or similar
        m = re.search(r"\bName\s*:\s*([A-Z][a-zA-Z'\-\s]{1,30})", text, re.IGNORECASE)
        if m:
            full_name = m.group(1).strip()

        # Fallback: filename-based name
        if not full_name:
            base = os.path.splitext(filename)[0]
            # Strip keywords like "resume", "cv", "notes"
            base_clean = re.sub(r"(_|\-)?(resume|cv|notes|profile|candidate)", "", base, flags=re.IGNORECASE)
            base_clean = re.sub(r"\d+", "", base_clean).strip()
            if base_clean:
                full_name = base_clean.replace("_", " ").replace("-", " ").title()
            else:
                full_name = "Unknown Candidate"

        # --- Links Extraction ---
        links = {}
        linkedin_match = re.search(r"(https?://(www\.)?linkedin\.com/in/[\w\-]+)", text, re.IGNORECASE)
        if linkedin_match:
            links["linkedin"] = linkedin_match.group(1)
        
        github_match = re.search(r"(https?://(www\.)?github\.com/[\w\-]+)", text, re.IGNORECASE)
        if github_match:
            links["github"] = github_match.group(1)

        # --- Skills Matching ---
        skills = []
        text_lower = text.lower()
        for s_keyword in self.skills_to_search:
            # Word boundary search for skills
            pattern = r"\b" + re.escape(s_keyword.lower()) + r"\b"
            if re.search(pattern, text_lower):
                skills.append(s_keyword)

        # --- Years of Experience Heuristic ---
        years_experience = None
        exp_match = re.search(r"(\d+(\.\d+)?)\s*(?:\+)?\s*(?:years?|yrs?)\s*(?:of\s*)?(?:experience|exp)\b", text_lower)
        if exp_match:
            try:
                years_experience = float(exp_match.group(1))
            except ValueError:
                pass

        # --- Location Extraction Heuristic ---
        location = None
        loc_match = re.search(r"\b(?:Location|Address|Lives in)\s*:\s*([^\n]+)", text, re.IGNORECASE)
        if loc_match:
            location = loc_match.group(1).strip()
        else:
            # Check for city/state/country pattern like "San Francisco, CA" or "New York, NY"
            city_state_match = re.search(r"\b([A-Z][a-zA-Z\s]+,\s*[A-Z]{2}(?:\s+[A-Z][a-zA-Z\s]+)?)", text)
            if city_state_match:
                location = city_state_match.group(1).strip()

        # --- Experience Extraction Heuristic ---
        experience = []
        # Find experience sections
        # Look for typical company markers like "Company:", "worked at", "Software Engineer at"
        work_block_matches = re.finditer(
            r"(?:Worked at|Software Engineer at|Engineer at|Developer at|Consultant at|Manager at)\s*([A-Za-z0-9\s]+)\b",
            text,
            re.IGNORECASE
        )
        for match in work_block_matches:
            comp = match.group(1).strip()
            # Stop if the company name looks like long prose
            if len(comp.split()) <= 4:
                experience.append({
                    "company": comp,
                    "title": "Software Engineer",  # fallback title
                    "start": None,
                    "end": None,
                    "summary": f"Role at {comp} extracted from unstructured text"
                })

        # --- Education Extraction Heuristic ---
        education = []
        # Scan for graduation/university keywords
        edu_keywords = ["university", "college", "institute of technology", "polytechnic"]
        for line in lines:
            line_lower = line.lower()
            if any(k in line_lower for k in edu_keywords):
                # Clean up and extract degree/major if visible
                degree = "Bachelor's"
                if "master" in line_lower or "m.s" in line_lower:
                    degree = "Master's"
                elif "phd" in line_lower or "ph.d" in line_lower:
                    degree = "PhD"
                
                # Check for year of graduation in the same line
                grad_year = None
                year_match = re.search(r"\b(19\d{2}|20\d{2})\b", line)
                if year_match:
                    grad_year = int(year_match.group(1))

                education.append({
                    "institution": line,
                    "degree": degree,
                    "field": "Computer Science",  # Heuristic fallback
                    "end_year": grad_year
                })

        # --- Projects Extraction Heuristic ---
        projects = []
        project_matches = re.finditer(r"(?:Project|Built|Developed)\s*:\s*([^\n]+)", text, re.IGNORECASE)
        for pm in project_matches:
            p_name = pm.group(1).strip()
            if len(p_name.split()) <= 6 and not p_name.lower().startswith("at "):
                projects.append({"name": p_name, "description": f"Project parsed from text: {p_name}", "url": None})

        # --- Certifications Extraction Heuristic ---
        certifications = []
        cert_keywords = ["certified", "certification", "certificate", "scrum master", "pmp", "aws"]
        for line in lines:
            line_lower = line.lower()
            if any(c_kw in line_lower for c_kw in cert_keywords):
                if len(line.split()) <= 8 and not any(char in line for char in ["@", ":", "/"]):
                    certifications.append(line.strip())

        # Determine headline
        headline = None
        headline_match = re.search(r"\b(?:Headline|Title|Role)\s*:\s*([^\n]+)", text, re.IGNORECASE)
        if headline_match:
            headline = headline_match.group(1).strip()
        elif lines and len(lines) > 1:
            # Often the second line of a resume is the headline
            second_line = lines[1]
            if len(second_line.split()) <= 6 and not any(c in second_line for c in ["@", ":", "/"]):
                headline = second_line

        # Recruiter Notes comments extraction
        comments = None
        if "notes" in filename.lower() or "recruiter" in filename.lower() or len(text.split()) < 150:
            comments = text.strip()

        return {
            "full_name": full_name,
            "emails": emails,
            "phones": phones,
            "location": location,
            "links": links,
            "headline": headline,
            "years_experience": years_experience,
            "skills": skills,
            "experience": experience,
            "education": education,
            "projects": projects,
            "certifications": certifications,
            "comments": comments,
            "source_metadata": {
                "type": "unstructured_text",
                "filename": filename,
                "length": len(text)
            }
        }
