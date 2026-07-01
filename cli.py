"""
cli.py

CLI entry point for the Multi-Source Candidate Data Transformer.
Provides commands to run the pipeline, view details, and validate schemas.
"""

import argparse
import json
import logging
import sys
from typing import List

from transformer.pipeline import CandidateTransformerPipeline

# Set up logging format
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("cli")


def main(args_list: List[str] = None):
    parser = argparse.ArgumentParser(
        description="Multi-Source Candidate Data Transformer - Eightfold Assignment"
    )
    parser.add_argument(
        "--inputs",
        nargs="+",
        required=True,
        help="One or more input files (CSV, JSON, Resume PDF/TXT) or GitHub profile URLs."
    )
    parser.add_argument(
        "--config",
        type=str,
        help="Path to a runtime projection configuration JSON file."
    )
    parser.add_argument(
        "--output",
        type=str,
        help="Path to save the resulting JSON. If not specified, prints to stdout."
    )
    parser.add_argument(
        "--github-token",
        type=str,
        help="Optional GitHub token to authenticate API calls and raise rate limits."
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print verbose logging details."
    )

    args = parser.parse_args(args_list)

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    else:
        logging.getLogger().setLevel(logging.INFO)

    logger.info("Initializing Transformer Pipeline...")
    pipeline = CandidateTransformerPipeline(github_token=args.github_token)

    # Load output config if specified
    config_data = None
    if args.config:
        try:
            logger.info(f"Loading projection config from: {args.config}")
            with open(args.config, "r", encoding="utf-8") as f:
                config_data = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            sys.exit(1)

    # Process pipeline
    logger.info(f"Running pipeline on {len(args.inputs)} sources...")
    candidate_results = pipeline.process(args.inputs, config_data)

    if not candidate_results:
        logger.warning("No candidates processed.")
        sys.exit(0)

    logger.info(f"Processed {len(candidate_results)} candidate profiles:")
    for idx, c in enumerate(candidate_results):
        name = c.get("name")
        is_valid = c.get("schema_valid", True)
        errors = c.get("validation_errors", [])
        
        status_str = "VALID" if is_valid else f"INVALID ({len(errors)} errors)"
        logger.info(f"  [{idx + 1}] {name} - Schema status: {status_str}")
        if errors:
            for err in errors:
                logger.warning(f"     - {err}")

    # Determine saving structure (save single dict if 1 candidate, else save list)
    to_save = []
    for c in candidate_results:
        # Use custom projected output if config was provided, else default canonical
        val = c.get("custom_output") if config_data else c.get("default_output")
        to_save.append(val)

    if len(to_save) == 1:
        output_data = to_save[0]
    else:
        output_data = to_save

    output_str = json.dumps(output_data, indent=2)

    if args.output:
        try:
            logger.info(f"Saving output to: {args.output}")
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(output_str)
        except Exception as e:
            logger.error(f"Failed to write output to file: {e}")
            sys.exit(1)
    else:
        print("\n--- Pipeline Result ---")
        print(output_str)
        print("-----------------------")


if __name__ == "__main__":
    main()
