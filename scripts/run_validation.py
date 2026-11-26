"""
Command-line entry point for the Education Data Validation & Consolidation Toolkit.

Usage:
    python scripts/run_validation.py \
        --input data/input/ \
        --output outputs/ \
        --config data/reference/schema.json
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Ensure `src/` is on sys.path when invoked directly as `python scripts/run_validation.py`
ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from education_validator.config import ValidationConfig  # noqa: E402
from education_validator.pipeline import ValidationPipeline  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Education Data Validation & Consolidation Toolkit CLI",
    )
    parser.add_argument(
        "--input",
        "-i",
        type=str,
        default=str(ROOT_DIR / "data" / "input"),
        help="Path to the input directory containing .xlsx/.csv files or a single file.",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        default=str(ROOT_DIR / "outputs"),
        help="Path to the output directory for consolidated datasets and validation reports.",
    )
    parser.add_argument(
        "--config",
        "-c",
        type=str,
        default=str(ROOT_DIR / "data" / "reference" / "schema.json"),
        help="Path to the JSON schema and validation rules configuration file.",
    )
    parser.add_argument(
        "--classifications",
        type=str,
        default=None,
        help="Optional explicit path to classifications.json (auto-detected alongside --config if omitted).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = ValidationConfig.from_files(
        schema_path=args.config,
        classifications_path=args.classifications,
    )
    pipeline = ValidationPipeline(config=config)
    result = pipeline.run(input_path=args.input, output_dir=args.output)
    print(pipeline.format_cli_summary(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
