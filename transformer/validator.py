"""
transformer/validator.py

Validates candidate records against the default schema using jsonschema.
Degrades gracefully on errors by logging validation warnings instead of crashing.
"""

import json
import os
import logging
from typing import Any, Dict, List, Tuple

logger = logging.getLogger(__name__)

try:
    import jsonschema
    _JSONSCHEMA_AVAILABLE = True
except ImportError:
    _JSONSCHEMA_AVAILABLE = False
    logger.warning("jsonschema library not found; schema validation will be mocked.")


class SchemaValidator:
    """
    Validates output payloads against the candidate schema.
    """

    def __init__(self, schema_path: str = None):
        self.schema = {}
        if not schema_path:
            # Look relative to package path
            curr_dir = os.path.dirname(os.path.abspath(__file__))
            schema_path = os.path.join(curr_dir, "..", "schema", "candidate_schema.json")
            
        if os.path.exists(schema_path):
            try:
                with open(schema_path, "r", encoding="utf-8") as f:
                    self.schema = json.load(f)
            except Exception as e:
                logger.error(f"Failed to load schema from {schema_path}: {e}")
        else:
            logger.warning(f"Schema file not found at {schema_path}. Running with empty validation.")

    def validate(self, data: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Validates candidate JSON data against the schema.
        Returns:
            Tuple of (is_valid: bool, errors: List[str])
        """
        if not self.schema:
            return True, []

        if not _JSONSCHEMA_AVAILABLE:
            # Minimal sanity check as fallback
            errors = []
            if "candidate_id" not in data:
                errors.append("Missing required field: candidate_id")
            if "full_name" not in data:
                errors.append("Missing required field: full_name")
            return len(errors) == 0, errors

        try:
            jsonschema.validate(instance=data, schema=self.schema)
            return True, []
        except jsonschema.ValidationError as ve:
            # Return validation details without throwing exception (graceful degradation)
            logger.warning(f"Schema validation warning: {ve.message} at path {list(ve.absolute_path)}")
            return False, [f"{ve.message} at {'.'.join(str(p) for p in ve.absolute_path)}"]
        except Exception as e:
            logger.error(f"Unexpected schema validation error: {e}")
            return False, [str(e)]
