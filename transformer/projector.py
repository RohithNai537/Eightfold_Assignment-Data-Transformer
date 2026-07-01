"""
transformer/projector.py

Accepts a runtime configuration dictionary and reshapes a canonical record.
Handles field selection, remapping (path traversal), per-field normalization,
provenance/confidence toggling, and missing value behavior (null, omit, or error).
"""

import logging
import re
from typing import Any, Dict, List, Optional
from transformer.normalizers.phone import normalize_phone
from transformer.normalizers.skills import normalize_skill

logger = logging.getLogger(__name__)


class ProjectorError(Exception):
    """Raised when projection fails, e.g., required field is missing and policy is error."""
    pass


class OutputProjector:
    """
    Reshapes canonical candidate records based on a runtime configuration.
    """

    def project(self, canonical: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Projects a canonical record into the configured output shape.
        """
        projected = {}
        fields_config = config.get("fields", [])
        on_missing_global = config.get("on_missing", "null")  # "null", "omit", "error"
        include_confidence = config.get("include_confidence", True)
        include_provenance = config.get("include_provenance", True)

        for field_cfg in fields_config:
            target_path = field_cfg.get("path")
            from_path = field_cfg.get("from", target_path)
            field_type = field_cfg.get("type", "string")
            required = field_cfg.get("required", False)
            norm_type = field_cfg.get("normalize")

            # Extract the raw value from the canonical record using the path
            val = self._resolve_path(canonical, from_path)

            # Check if missing
            is_missing = val is None or (isinstance(val, list) and len(val) == 0)

            if is_missing:
                if required:
                    if on_missing_global == "error" or field_cfg.get("on_missing") == "error":
                        raise ProjectorError(f"Required field '{target_path}' (from '{from_path}') is missing.")
                
                # Apply missing value policy
                on_miss = field_cfg.get("on_missing", on_missing_global)
                if on_miss == "omit":
                    continue
                elif on_miss == "null":
                    projected[target_path] = None
                    continue
                else:
                    projected[target_path] = None
                    continue

            # Apply per-field normalization if requested
            if norm_type:
                val = self._apply_normalization(val, norm_type)

            projected[target_path] = val

        # Handle provenance and confidence toggles
        if include_confidence and "overall_confidence" in canonical:
            projected["overall_confidence"] = canonical["overall_confidence"]
            # If skills array is in projected output, and we have skills confidence, we can enrich it
            if "skills" in projected and isinstance(projected["skills"], list):
                # Enrich list items if they are dicts
                enriched_skills = []
                for s in projected["skills"]:
                    if isinstance(s, str):
                        # Find confidence from canonical
                        canon_skill = next((cs for cs in canonical.get("skills", []) if cs["name"] == s), None)
                        conf = canon_skill["confidence"] if canon_skill else 0.5
                        enriched_skills.append({"name": s, "confidence": conf})
                    else:
                        enriched_skills.append(s)
                projected["skills"] = enriched_skills

        if include_provenance and "provenance" in canonical:
            projected["provenance"] = canonical["provenance"]

        return projected

    def _resolve_path(self, data: Dict[str, Any], path: str) -> Any:
        """
        Resolves path strings on the dictionary.
        Supports:
        - Simple keys: "full_name"
        - Array indexing: "emails[0]"
        - Array projections: "skills[].name"
        """
        if not path:
            return None

        # Handle array projection: e.g. "skills[].name"
        if "[].name" in path:
            base_key = path.split("[].name")[0]
            arr = data.get(base_key)
            if isinstance(arr, list):
                return [item.get("name") if isinstance(item, dict) else item for item in arr if item]
            return []

        # Handle explicit array index: e.g. "emails[0]"
        m = re.match(r"^(\w+)\[(\d+)\]$", path)
        if m:
            base_key = m.group(1)
            idx = int(m.group(2))
            arr = data.get(base_key)
            if isinstance(arr, list) and idx < len(arr):
                return arr[idx]
            return None

        # Standard dot notation or flat key lookup
        parts = path.split(".")
        curr = data
        for p in parts:
            if isinstance(curr, dict):
                curr = curr.get(p)
            else:
                return None
        return curr

    def _apply_normalization(self, val: Any, norm_type: str) -> Any:
        """
        Apply requested normalization type to value.
        """
        if not val:
            return val

        norm_type = norm_type.upper().strip()

        # Handle list vs scalar normalization
        if isinstance(val, list):
            return [self._apply_normalization(item, norm_type) for item in val]

        if norm_type in ("E.164", "E164", "PHONE"):
            return normalize_phone(str(val))
        elif norm_type in ("CANONICAL", "SKILL", "CANONICAL_SKILL"):
            return normalize_skill(str(val))

        return val
