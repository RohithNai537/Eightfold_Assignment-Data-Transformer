# Multi-Source Candidate Data Transformer

A production-grade Python pipeline that ingests candidate data from **multiple heterogeneous sources**, normalizes and merges it, resolves conflicts using source confidence scoring, and outputs clean **canonical candidate profiles** — all validated against a strict JSON schema.

Built as the **Eightfold Engineering Intern (Jul–Dec 2026)** assignment.

---

## Table of Contents

1. [Supported Sources](#supported-sources)
2. [Pipeline Stages](#pipeline-stages)
3. [How Matching Works](#how-matching-works)
4. [How Merging Works](#how-merging-works)
5. [How Confidence Works](#how-confidence-works)
6. [How Provenance Works](#how-provenance-works)
7. [Normalization Details](#normalization-details)
8. [Projection Config](#projection-config)
9. [Canonical Profile Schema](#canonical-profile-schema)
10. [Running the Application](#running-the-application)
11. [Running Tests](#running-tests)
12. [Sample Inputs & Outputs](#sample-inputs--outputs)
13. [Project Structure](#project-structure)

---

## Supported Sources

| Source Type        | Format       | Example                                      |
|--------------------|--------------|----------------------------------------------|
| Recruiter CSV      | Structured   | `sample_inputs/recruiter.csv`                |
| ATS JSON           | Structured   | `sample_inputs/ats_blob.json`                |
| Resume PDF         | Unstructured | `candidate_resume.pdf`                       |
| Resume DOCX        | Unstructured | `candidate_resume.docx`                      |
| Resume TXT         | Unstructured | `sample_inputs/resume.txt`                   |
| Recruiter Notes    | Unstructured | `sample_inputs/recruiter_notes.txt`          |
| GitHub Profile URL | Live/Mock    | `https://github.com/johndoe`                 |
| LinkedIn Profile URL | Live/Mock  | `https://linkedin.com/in/johndoe`            |

All extractors return a **single common internal format** (`dict`) before normalization. This ensures the pipeline is source-agnostic from the merge stage onward.

---

## Pipeline Stages

```
Input Sources (CSV / JSON / TXT / PDF / DOCX / URL)
         │
         ▼
 1. Detect Source Type  ← detectors.py
         │
         ▼
 2. Parse & Extract     ← extractors/
         │
         ▼
 3. Normalize Fields    ← normalizers/
         │
         ▼
 4. Create Internal Candidate Objects
         │
         ▼
 5. Match / Cluster     ← pipeline.py: records_match()
         │
         ▼
 6. Merge Matching Records ← merger.py
         │
         ▼
 7. Resolve Conflicts   ← merger.py: resolve_single_field()
         │
         ▼
 8. Assign Confidence   ← scorer.py
         │
         ▼
 9. Track Provenance    ← merger.py: provenance_log
         │
         ▼
10. Generate Canonical Profile
         │
         ▼
11. Apply Projection Config ← projector.py
         │
         ▼
12. Validate Against Schema ← validator.py
         │
         ▼
13. Return Final JSON
```

---

## How Matching Works

Two records are considered to represent the **same candidate** if **at least one** of the following strong identifiers matches, checked in priority order:

| Priority | Identifier      | Notes                                         |
|----------|-----------------|-----------------------------------------------|
| 1        | `candidate_id`  | Exact string match                            |
| 2        | `email`         | Case-insensitive; any email overlap           |
| 3        | `phone`         | E.164-normalised; any phone overlap           |
| 4        | LinkedIn URL    | Case-insensitive; trailing slash ignored      |
| 5        | GitHub URL      | Case-insensitive; trailing slash ignored      |
| 6        | Full Name       | Alphanumeric-only, lowercase comparison       |

**Key invariant**: Records that do **not** share any identifier are **never merged** — they remain as separate candidate profiles.

### Example

```
CSV row:   { candidate_id: "C001", email: "john@example.com" }
ATS JSON:  { candidate_id: "C001", email: "john@example.com" }
Resume:    { email: "john@example.com", name: "John Doe" }
Notes:     { email: "john@example.com" }
```
→ All 4 records match on email → **merged into one profile**

```
CSV row:   { candidate_id: "C002", email: "priya@techcorp.io" }
ATS JSON:  { candidate_id: "C003", email: "rohith@startup.com" }
```
→ No shared identifier → **two separate profiles**

---

## How Merging Works

Once records are clustered, `CandidateMerger.merge()` produces one canonical record:

### Single-Value Fields (conflict resolution)
Fields like `full_name`, `location`, `headline`, `years_experience` are resolved by **highest source confidence**:

| Source          | Confidence |
|-----------------|------------|
| ATS JSON        | 0.95       |
| Recruiter CSV   | 0.90       |
| GitHub Profile  | 0.75       |
| LinkedIn Profile| 0.70       |
| Resume / Text   | 0.50       |
| Recruiter Notes | 0.40       |

If ATS says `company = "Google Inc."` and resume says `company = "Google"`, the ATS value wins — and both are recorded in provenance with a reason.

### List Fields (union + deduplication)
`emails`, `phones`, `skills`, `experience`, `education`, `certifications`, `projects` are **unioned** across all sources with case-insensitive deduplication:

- Skills: deduplicated by canonical name — `"python3"` and `"Python"` both become `"Python"` (counted once)
- Experience: deduplicated by `(company, title)` pair
- Education: deduplicated by `institution`

---

## How Confidence Works

Every field gets a confidence score. The overall profile confidence is a weighted combination:

| Component                            | Weight |
|--------------------------------------|--------|
| Source agreement (name/email/phone)  | 50%    |
| Data completeness                    | 30%    |
| Skills cross-source verification     | 20%    |

**Skill confidence** depends on how many sources mention the skill:

| Sources mentioning skill | Confidence |
|--------------------------|------------|
| 3 or more                | 1.00       |
| 2                        | 0.85       |
| 1 (ATS / CSV)            | 0.70       |
| 1 (GitHub)               | 0.60       |
| 1 (unstructured text)    | 0.40       |

---

## How Provenance Works

Every field in a canonical profile has a provenance entry:

```json
{
  "field": "emails[]",
  "source": "ats_json",
  "method": "extraction_union",
  "confidence": 0.95
}
```

| Key          | Description                                             |
|--------------|---------------------------------------------------------|
| `field`      | The canonical field name (e.g. `full_name`, `emails[]`) |
| `source`     | Source type that contributed the value                  |
| `method`     | How the value was chosen / extracted                    |
| `confidence` | Source-level confidence at extraction time              |

Methods include: `highest_confidence_select`, `primary_id_select`, `extraction_union`, `link_priority_select`, `nested_extraction`, `canonicalization`, `deterministic_fallback_hash`.

---

## Normalization Details

| Field         | Normalization Applied                           |
|---------------|-------------------------------------------------|
| `emails`      | Lowercase, strip whitespace/trailing dots, regex validation |
| `phones`      | E.164 format (`+15550192834`) via `phonenumbers` or regex fallback |
| `dates`       | `YYYY-MM` format; `"present"` for open roles   |
| `location`    | `{"city", "region", "country"}` dict; ISO-3166-1 alpha-2 country codes |
| `company`     | Strip Inc/LLC/Corp/Ltd suffixes; resolve known synonyms (Google Inc. → Google) |
| `skills`      | Canonical name map (js → JavaScript, k8s → Kubernetes, golang → Go) |
| `links`       | Structured as `{"linkedin", "github", "portfolio", "other[]}` |
| `full_name`   | Title-case, whitespace collapsed                |
| `headline`    | Title-case, whitespace collapsed                |

---

## Projection Config

The pipeline accepts a runtime JSON config to reshape the output **without code changes**:

```json
{
  "fields": [
    { "path": "full_name",      "type": "string", "required": true },
    { "path": "primary_email",  "from": "emails[0]", "type": "string" },
    { "path": "phone",          "from": "phones[0]", "type": "string", "normalize": "E.164" },
    { "path": "display_skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical" }
  ],
  "include_confidence": true,
  "include_provenance": false,
  "on_missing": "null"
}
```

| Config Key          | Values                     | Description                                      |
|---------------------|----------------------------|--------------------------------------------------|
| `path`              | target field name          | Key in projected output                          |
| `from`              | source path expression     | `field`, `field[0]`, `field[].subkey`            |
| `type`              | `string`, `number`, etc.   | Informational type hint                          |
| `required`          | `true` / `false`           | Raises `ProjectorError` if missing + on_missing=error |
| `normalize`         | `E.164`, `canonical`       | Post-extraction normalization to apply           |
| `on_missing`        | `null`, `omit`, `error`    | Per-field override of global policy              |
| `include_confidence`| `true` / `false`           | Append `overall_confidence` to output            |
| `include_provenance`| `true` / `false`           | Append `provenance` array to output              |
| `on_missing` (global)| `null`, `omit`, `error`   | Default missing-field behaviour                  |

---

## Canonical Profile Schema

Each candidate produces one canonical profile matching `schema/candidate_schema.json`:

```json
{
  "candidate_id": "C001",
  "full_name": "John Doe",
  "emails": ["johndoe@example.com"],
  "phones": ["+15550192834"],
  "location": { "city": "San Francisco", "region": "CA", "country": "US" },
  "links": {
    "linkedin": "https://linkedin.com/in/johndoe",
    "github": "https://github.com/johndoe",
    "portfolio": null,
    "other": []
  },
  "headline": "Senior Software Engineer",
  "years_experience": 7,
  "skills": [
    { "name": "Python",     "confidence": 1.0,  "sources": ["ats_json", "recruiter_csv"] },
    { "name": "Docker",     "confidence": 0.70, "sources": ["recruiter_csv"] }
  ],
  "experience": [
    { "company": "Google", "title": "Senior Software Engineer",
      "start": "2018-06", "end": "present", "summary": "..." }
  ],
  "education": [
    { "institution": "MIT", "degree": "Bachelor's", "field": "Computer Science", "end_year": 2017 }
  ],
  "projects": [],
  "certifications": [],
  "provenance": [
    { "field": "full_name", "source": "ats_json",
      "method": "highest_confidence_select", "confidence": 0.95 }
  ],
  "overall_confidence": 0.87
}
```

**Multiple candidates** → an **array** of the above objects. The pipeline **never** merges unrelated candidates.

---

## Running the Application

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

> **Note**: `phonenumbers` and `pycountry` are optional. The pipeline degrades gracefully with regex-based fallbacks when they are unavailable.

### 2. Run the Web UI

```bash
python app.py
```

Then open **http://localhost:5000** in your browser.

The dashboard lets you:
- Paste or upload CSV / ATS JSON / Recruiter Notes / Resume files
- Configure a runtime projection config
- Click **Load Mock Data** to prefill all four channels with sample data for John Doe, Priya Sharma, Rohith Naidu, and Anjali Reddy
- Click **Consolidate & Transform** to run the pipeline
- Browse per-candidate results, skills matrix, provenance timeline, and raw JSON

### 3. CLI Usage

Process sources from the command line and write output to a file:

```bash
# Default canonical output
python -c "
import json
from transformer.pipeline import CandidateTransformerPipeline
p = CandidateTransformerPipeline()
results = p.process([
    'sample_inputs/recruiter.csv',
    'sample_inputs/ats_blob.json',
    'sample_inputs/recruiter_notes.txt',
    'sample_inputs/resume.txt',
])
print(json.dumps([r['default_output'] for r in results], indent=2))
"

# With custom projection config
python -c "
import json
from transformer.pipeline import CandidateTransformerPipeline
with open('configs/custom_config.json') as f:
    config = json.load(f)
p = CandidateTransformerPipeline()
results = p.process(['sample_inputs/recruiter.csv'], output_config=config)
print(json.dumps([r['custom_output'] for r in results], indent=2))
"
```

### 4. API Endpoint

```bash
# POST to /api/transform with form data
curl -X POST http://localhost:5000/api/transform \
  -F "recruiter_csv=@sample_inputs/recruiter.csv" \
  -F "ats_json=@sample_inputs/ats_blob.json"
```

Response structure:
```json
{
  "success": true,
  "total_candidates": 4,
  "candidates": [
    {
      "name": "John Doe",
      "default_output": { ... },
      "custom_output": { ... },
      "schema_valid": true,
      "validation_errors": []
    }
  ],
  "sources_loaded": [
    { "name": "Recruiter CSV", "loaded": true },
    { "name": "ATS JSON",      "loaded": true }
  ]
}
```

---

## Running Tests

```bash
# Run all tests with verbose output
python -m pytest tests/ -v

# Run with coverage report
python -m pytest tests/ --cov=transformer --cov-report=term-missing

# Run a specific test module
python -m pytest tests/test_pipeline.py -v
python -m pytest tests/test_merger.py -v
python -m pytest tests/test_normalizers.py -v
python -m pytest tests/test_projector.py -v
```

### Test Coverage

| Test Module           | What Is Tested                                                              |
|-----------------------|-----------------------------------------------------------------------------|
| `test_pipeline.py`    | End-to-end: single/multi candidate, all source types, merging, conflict resolution, missing fields, projection, schema validation |
| `test_merger.py`      | Conflict resolution, list deduplication, link merging, provenance, ID gen  |
| `test_normalizers.py` | Phone, date, skills, location, company, email normalizers                   |
| `test_projector.py`   | Field selection, renaming, path resolution, normalisation, missing policies |

---

## Sample Inputs & Outputs

### Input Files (`sample_inputs/`)

**`recruiter.csv`** — 4 candidates:
```
candidate_id,name,email,phone,current_company,title,experience,skills
C001,John Doe,johndoe@example.com,1-555-019-2834,Google,Senior Software Engineer,7 years,"Python, Django, Docker, Kubernetes, Redis"
C002,Priya Sharma,priya.sharma@techcorp.io,+91-98765-43210,Microsoft,Data Scientist,5 years,"Python, TensorFlow, PyTorch, SQL, Machine Learning"
C003,Rohith Naidu,rohith.n@startup.com,+91-99887-76655,Flipkart,Backend Engineer,3 years,"Java, Spring Boot, PostgreSQL, AWS, Docker"
C004,Anjali Reddy,anjali.r@globalsoft.com,+1-415-234-5678,Amazon,ML Engineer,6 years,"Python, NLP, PyTorch, Spark, Kafka"
```

**`ats_blob.json`** — C001 (John Doe) + C002 (Priya Sharma) with richer data → merges with CSV

**`recruiter_notes.txt`** — Interview notes referencing John Doe by email → merges into C001

**`resume.txt`** — John Doe's resume text → merges into C001

### Expected Output

```
4 distinct candidate profiles:
  C001 John Doe       ← merged from 4 sources (CSV + ATS + Notes + Resume)
  C002 Priya Sharma   ← merged from 2 sources (CSV + ATS)
  C003 Rohith Naidu   ← CSV only
  C004 Anjali Reddy   ← CSV only
```

See `sample_outputs/default_output.json` for full canonical output.  
See `sample_outputs/custom_config_output.json` for projected output using `configs/custom_config.json`.

---

## Project Structure

```
EightFold Assignment/
├── app.py                          # Flask web server + /api/transform endpoint
├── requirements.txt                # Python dependencies
├── README.md                       # This file
├── design_doc.md                   # Technical design document
│
├── transformer/                    # Core pipeline package
│   ├── detectors.py                # Source type detection (CSV, JSON, GitHub, LinkedIn, etc.)
│   ├── pipeline.py                 # Orchestrates all stages: detect → extract → normalize → match → merge → score → project → validate
│   ├── merger.py                   # Conflict resolution + provenance tracking
│   ├── scorer.py                   # Confidence scoring (per-field + overall)
│   ├── projector.py                # Runtime output projection / reshaping
│   ├── validator.py                # JSON Schema validation
│   │
│   ├── extractors/
│   │   ├── csv_extractor.py        # Recruiter CSV → internal format
│   │   ├── ats_json_extractor.py   # ATS JSON blob → internal format
│   │   ├── text_extractor.py       # Resume / Notes TXT, PDF, DOCX → internal format
│   │   ├── github_extractor.py     # GitHub profile URL → internal format
│   │   └── linkedin_extractor.py   # LinkedIn profile URL → internal format
│   │
│   └── normalizers/
│       ├── email.py                # Lowercase + RFC validation
│       ├── phone.py                # E.164 via phonenumbers + regex fallback
│       ├── date.py                 # YYYY-MM + "present" normalization
│       ├── location.py             # city/region/country dict + ISO-3166-1 alpha-2
│       ├── company.py              # Suffix stripping + synonym map
│       └── skills.py               # Canonical skill names + deduplication
│
├── schema/
│   └── candidate_schema.json       # JSON Schema (Draft-07) for canonical profiles
│
├── configs/
│   └── custom_config.json          # Example projection config
│
├── templates/
│   └── index.html                  # Web UI dashboard
│
├── sample_inputs/
│   ├── recruiter.csv
│   ├── ats_blob.json
│   ├── recruiter_notes.txt
│   └── resume.txt
│
├── sample_outputs/
│   ├── default_output.json         # Canonical profiles from all sample inputs
│   └── custom_config_output.json   # Projected output using custom_config.json
│
└── tests/
    ├── test_pipeline.py            # End-to-end pipeline tests
    ├── test_merger.py              # Merger unit tests
    ├── test_normalizers.py         # Normalizer unit tests
    └── test_projector.py           # Projector unit tests
```
