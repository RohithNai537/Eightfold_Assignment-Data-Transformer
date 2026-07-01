# Technical Design: Multi-Source Candidate Data Transformer

## 1. System Pipeline Architecture
The processing pipeline is structured as an ordered, deterministic series of transformations:

$$\text{Ingest} \longrightarrow \text{Detect} \longrightarrow \text{Extract} \longrightarrow \text{Normalize} \longrightarrow \text{Merge} \longrightarrow \text{Score} \longrightarrow \text{Project} \longrightarrow \text{Validate} \longrightarrow \text{Output}$$

1. **Ingest**: Consumes filepath inputs, string buffers, or URLs.
2. **Detect**: Infers source format based on file extension, URL signatures (e.g., `github.com`), or content heuristics.
3. **Extract**: Parses the raw document and maps fields to intermediate structures using custom rules.
4. **Normalize**: standardizes field values (phone E.164 formats, date YYYY-MM formats, ISO 3166-1 alpha-2 countries, skill synonyms).
5. **Merge**: Aggregates records, resolving conflicts using deterministic source priority.
6. **Score**: Calculates individual skill and overall verification confidence based on source agreement.
7. **Project**: Reshapes the canonical profile at runtime using a dynamic projection schema config.
8. **Validate**: Asserts that the output strictly adheres to the requested JSON schema.

---

## 2. Output Schema & Normalization Rules
The internal canonical schema is defined as:
* **candidate_id**: String, generated deterministically from primary email or full name.
* **full_name**: Cleaned title-case string.
* **emails**: String array, validated via standard format.
* **phones**: String array normalized to **E.164** format (e.g. `+15551234567`).
* **location**: Object `{ city, region, country }`. `country` is strictly **ISO-3166-1 alpha-2** format.
* **links**: Object `{ linkedin, github, portfolio, other: [] }`.
* **skills**: Array of `{ name, confidence, sources: [] }` with canonical skill names.
* **experience**: Array of `{ company, title, start (YYYY-MM), end (YYYY-MM | "present"), summary }`.
* **education**: Array of `{ institution, degree, field, end_year (Integer) }`.

---

## 3. Merge & Conflict-Resolution Policy
To resolve overlapping fields, sources are ranked by structural integrity and reliability:
$$\text{ATS JSON (100)} > \text{Recruiter CSV (90)} > \text{GitHub Profile (70)} > \text{Resume Text (50)} > \text{Recruiter Notes (30)}$$

* **Single-value fields** (e.g., `full_name`, `headline`): Assigned from the highest-priority available source.
* **Aggregated lists** (e.g., `emails`, `phones`): Accumulated as a union of unique values across all sources.
* **Nested lists** (e.g., `experience`, `education`): Deduplicated by compound keys (e.g., `company` + `title`, `institution` + `degree`).
* **Skills**: Aggregated across all sources. Confidence scores are calculated as:
  * **High (1.0)**: Verified across $\ge 3$ independent source types.
  * **Medium (0.6 - 0.7)**: Single structured source (ATS/CSV) or GitHub.
  * **Low (0.4)**: Single unstructured text source.

---

## 4. Runtime Custom-Output Configuration
A projection layer executes without engine code modifications:
* **Path Resolution**: Evaluates JSON path traversals, including array indexes (`emails[0]`) and array slice projections (`skills[].name`).
* **Normalization Toggles**: Normalizes on-the-fly to requested target format.
* **Missing Value Policies**:
  * `null`: Output a null value.
  * `omit`: Exclude key entirely from target object.
  * `error`: Raise exception on missing required values.

---

## 5. Edge Cases & Scope Limits
1. **Source Rate Limits**: GitHub API limits are bypassed using local offline mocks for test candidates and standard fallback mock generators.
2. **Circular Date Ranges**: Handled by enforcing that `start` $\le$ `end` (and treating `"present"` as infinity).
3. **Multi-candidate Clashes**: Deduped via unique emails or name normalization to ensure distinct candidate IDs.
4. **Time-Constrained Cuts**: Natural Language Processing (NLP) named entity recognition (NER) for complex free-form text parser is replaced with high-quality regex and keyword-phrase heuristics to maintain high performance and simplicity.
