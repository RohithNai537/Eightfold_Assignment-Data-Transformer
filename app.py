"""
app.py

Flask Web Application providing a premium, interactive user interface
for the Multi-Source Candidate Data Transformer.
Allows uploading/pasting recruiter CSV, ATS JSON, recruiter notes, and resume text,
applies the transformation pipeline in real time, and renders interactive results.
"""

import json
import os
import tempfile
from flask import Flask, jsonify, render_template, request
from transformer.pipeline import CandidateTransformerPipeline

app = Flask(__name__)

# Default custom projection configuration to populate the UI
DEFAULT_UI_CONFIG = {
  "fields": [
    { "path": "full_name", "type": "string", "required": True },
    { "path": "primary_email", "from": "emails[0]", "type": "string", "required": True },
    { "path": "phone", "from": "phones[0]", "type": "string", "normalize": "E.164" },
    { "path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical" }
  ],
  "include_confidence": True,
  "on_missing": "null"
}


@app.route("/")
def index():
    return render_template("index.html", default_config=json.dumps(DEFAULT_UI_CONFIG, indent=2))


@app.route("/api/transform", methods=["POST"])
def transform():
    # Detect request content type
    is_json = request.is_json
    
    if is_json:
        data = request.json or {}
        csv_content = data.get("recruiter_csv", "").strip()
        ats_content = data.get("ats_json", "").strip()
        notes_content = data.get("recruiter_notes", "").strip()
        resume_content = data.get("resume_text", "").strip()
        config_str = data.get("custom_config", "").strip()
        
        # Files are not supported in plain JSON requests
        csv_file = None
        ats_file = None
        notes_file = None
        resume_file = None
    else:
        # Retrieve from multipart/form-data
        data = request.form or {}
        csv_content = data.get("recruiter_csv", "").strip()
        ats_content = data.get("ats_json", "").strip()
        notes_content = data.get("recruiter_notes", "").strip()
        resume_content = data.get("resume_text", "").strip()
        config_str = data.get("custom_config", "").strip()

        # Retrieve file objects
        csv_file = request.files.get("csv_file")
        ats_file = request.files.get("ats_file")
        notes_file = request.files.get("notes_file")
        resume_file = request.files.get("resume_file")

    # Parse config
    config_data = None
    if config_str:
        try:
            config_data = json.loads(config_str)
        except Exception as e:
            return jsonify({"success": False, "error": f"Invalid custom configuration JSON: {e}"}), 400

    # Tracks sources loaded for the UI validation checklist
    sources_loaded = []
    temp_files = []
    sources = []

    def handle_input(file_obj, text_content, default_filename, prefix, suffix):
        """Helper to save uploaded file or text to temp file and update sources list."""
        if file_obj and file_obj.filename:
            # Safe extension lookup
            original_ext = os.path.splitext(file_obj.filename)[1].lower()
            if not original_ext:
                original_ext = suffix
                
            clean_prefix = "uploaded_" + os.path.splitext(file_obj.filename)[0] + "_"
            clean_prefix = "".join(c if c.isalnum() or c == "_" else "" for c in clean_prefix)[:50]
            
            f = tempfile.NamedTemporaryFile(prefix=clean_prefix, suffix=original_ext, delete=False)
            file_obj.save(f.name)
            f.close()
            temp_files.append(f.name)
            sources.append(f.name)
            sources_loaded.append({"loaded": True, "name": file_obj.filename})
        elif text_content:
            f = tempfile.NamedTemporaryFile(prefix=prefix, suffix=suffix, mode="w", delete=False, encoding="utf-8")
            f.write(text_content)
            f.close()
            temp_files.append(f.name)
            sources.append(f.name)
            sources_loaded.append({"loaded": True, "name": default_filename + " (pasted text)"})
        else:
            sources_loaded.append({"loaded": False, "name": default_filename + " (not provided)"})

    try:
        # Ingest each source tab channel
        handle_input(csv_file, csv_content, "recruiter.csv", "recruiter_csv_", ".csv")
        handle_input(ats_file, ats_content, "ats.json", "ats_json_", ".json")
        handle_input(notes_file, notes_content, "recruiter_notes.txt", "recruiter_notes_", ".txt")
        handle_input(resume_file, resume_content, "resume.txt", "resume_", ".txt")

        if not sources:
            return jsonify({
                "success": False, 
                "error": "No source inputs provided. Please load mock data, enter text, or upload files."
            }), 400

        # Execute Pipeline (returns list of per-candidate result dicts)
        pipeline = CandidateTransformerPipeline()
        candidate_results = pipeline.process(sources, output_config=config_data)

        if not candidate_results:
            return jsonify({
                "success": True,
                "candidates": [],
                "default_output": None,
                "custom_output": None,
                "schema_valid": True,
                "validation_errors": [],
                "sources_loaded": sources_loaded,
                "message": "No candidates could be extracted from the provided inputs."
            })

        # Build response candidates array
        candidates = []
        for cr in candidate_results:
            candidates.append({
                "name": cr.get("name", "Unknown Candidate"),
                "default_output": cr.get("default_output"),
                "custom_output": cr.get("custom_output"),
                "schema_valid": cr.get("schema_valid", True),
                "validation_errors": cr.get("validation_errors", []),
            })

        # Aggregate validation status across all candidates
        all_valid = all(c["schema_valid"] for c in candidates)
        all_errors = []
        for c in candidates:
            all_errors.extend(c["validation_errors"])

        return jsonify({
            "success": True,
            "candidates": candidates,
            # Legacy single-candidate fields (first candidate) for backwards compat
            "default_output": candidates[0]["default_output"],
            "custom_output": candidates[0]["custom_output"],
            "schema_valid": all_valid,
            "validation_errors": all_errors,
            "sources_loaded": sources_loaded
        })

    except Exception as e:
        app.logger.error(f"Transformation failed: {e}", exc_info=True)
        return jsonify({"success": False, "error": str(e)}), 500

    finally:
        # Clean up temp files
        for temp_path in temp_files:
            try:
                os.remove(temp_path)
            except Exception:
                pass


if __name__ == "__main__":
    app.run(debug=True, port=5000)
