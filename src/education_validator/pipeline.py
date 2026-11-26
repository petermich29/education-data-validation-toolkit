"""
End-to-end orchestration pipeline for the Education Data Validation & Consolidation Toolkit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path

import pandas as pd

from .config import Anomaly, ValidationConfig
from .data_cleaner import DataCleaner
from .data_consolidator import ConsolidationResult, DataConsolidator
from .duplicate_detector import DuplicateDetector
from .excel_reader import ExcelReader
from .indicator_calculator import IndicatorCalculator
from .report_generator import ReportGenerator
from .schema_validator import SchemaValidator
from .validation_rules import ValidationRuleEngine

logger = logging.getLogger("education_validator")


@dataclass
class PipelineRunResult:
    """Comprehensive outcome of a full validation, calculation, and consolidation run."""

    files_detected: int
    files_read: int
    rules_executed: int
    anomalies: list[Anomaly]
    consolidation: ConsolidationResult
    output_files: dict[str, Path] = field(default_factory=dict)

    @property
    def errors_detected(self) -> int:
        return sum(1 for a in self.anomalies if a.severity == "ERROR")

    @property
    def warnings_detected(self) -> int:
        return sum(1 for a in self.anomalies if a.severity == "WARNING")


class ValidationPipeline:
    """
    Orchestrates the 7-stage data processing workflow:
    1. File discovery and loading
    2. Structural schema validation
    3. Normalization and data cleaning
    4. Quality control & duplicate detection
    5. Statistical indicator calculation & verification
    6. Multi-country consolidation
    7. Excel, CSV, JSON, and text log report generation
    """

    TOTAL_VALIDATION_RULES = 24

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()
        self.reader = ExcelReader(self.config)
        self.schema_validator = SchemaValidator(self.config)
        self.cleaner = DataCleaner(self.config)
        self.duplicate_detector = DuplicateDetector(self.config)
        self.rule_engine = ValidationRuleEngine(self.config)
        self.indicator_calculator = IndicatorCalculator(self.config)
        self.consolidator = DataConsolidator(self.config)
        self.report_generator = ReportGenerator()

    def run(
        self,
        input_path: Path | str,
        output_dir: Path | str,
        strict_sheet: bool = True,
    ) -> PipelineRunResult:
        """Execute the full validation and consolidation workflow."""
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        log_file = out_dir / "execution_log.txt"
        self._configure_file_logger(log_file)

        logger.info("Starting Education Data Validation & Consolidation Pipeline")
        logger.info("Input path: %s | Output directory: %s", input_path, out_dir)

        input_files = self.reader.discover_files(input_path)
        files_detected = len(input_files)
        files_read = 0
        logger.info("Discovered %d input file(s): %s", files_detected, [f.name for f in input_files])

        all_anomalies: list[Anomaly] = []
        processed_dfs: list[pd.DataFrame] = []

        for filepath in input_files:
            logger.info("Reading file: %s", filepath.name)
            read_res = self.reader.read_file(filepath, strict_sheet=strict_sheet)
            all_anomalies.extend(read_res.anomalies)

            if not read_res.success or read_res.dataframe is None:
                logger.error("Skipping file '%s' due to blocking read error.", filepath.name)
                continue

            files_read += 1

            # Stage 2: Structural & schema validation
            schema_res = self.schema_validator.validate(
                read_res.dataframe,
                source_file=read_res.source_file,
                sheet_name=read_res.sheet_name,
            )
            all_anomalies.extend(schema_res.anomalies)

            if not schema_res.is_valid:
                logger.error(
                    "File '%s' failed structural schema validation. Missing required columns: %s",
                    filepath.name,
                    schema_res.missing_required_columns,
                )
                continue

            # Stage 3: Normalization and safe type conversion
            clean_res = self.cleaner.clean(
                read_res.dataframe,
                column_mapping=schema_res.column_mapping,
            )
            all_anomalies.extend(clean_res.anomalies)
            df_clean = clean_res.dataframe

            # Stage 4a: Duplicate detection on logical key
            dup_anomalies = self.duplicate_detector.detect(df_clean)
            all_anomalies.extend(dup_anomalies)

            # Stage 4b: Statistical and domain validation rules
            rule_anomalies = self.rule_engine.validate(
                df_clean,
                type_error_cells=clean_res.type_error_cells,
            )
            all_anomalies.extend(rule_anomalies)

            # Stage 5: Indicator calculation & declared-vs-recalculated verification
            # Note: zero-teacher warning is already reported by teacher_classroom_coherence
            # so we avoid double-counting a warning on the same row while still flagging zero denominators
            ind_res = self.indicator_calculator.calculate_and_verify(
                df_clean,
                emit_zero_denominator_warnings=True,
            )
            all_anomalies.extend(ind_res.anomalies)

            processed_dfs.append(ind_res.dataframe)
            logger.info(
                "Completed processing '%s': %d records analyzed.",
                filepath.name,
                len(ind_res.dataframe),
            )

        # Stage 6: Multi-country consolidation
        consolidation = self.consolidator.consolidate(processed_dfs, all_anomalies)
        logger.info(
            "Consolidation complete: %d total records | %d clean valid | %d valid with warnings | %d rejected with errors.",
            consolidation.total_records,
            consolidation.clean_records_count,
            consolidation.records_with_warnings_only_count,
            consolidation.records_with_errors_count,
        )

        # Stage 7: Report generation
        output_files = self.report_generator.generate_all(
            output_dir=out_dir,
            consolidation=consolidation,
            anomalies=all_anomalies,
            files_detected=files_detected,
            files_read=files_read,
            rules_executed=self.TOTAL_VALIDATION_RULES,
        )
        output_files["execution_log_txt"] = log_file

        logger.info("All reports successfully generated in '%s'.", out_dir)

        return PipelineRunResult(
            files_detected=files_detected,
            files_read=files_read,
            rules_executed=self.TOTAL_VALIDATION_RULES,
            anomalies=all_anomalies,
            consolidation=consolidation,
            output_files=output_files,
        )

    @staticmethod
    def _configure_file_logger(log_file: Path) -> None:
        logger.setLevel(logging.INFO)
        for h in list(logger.handlers):
            logger.removeHandler(h)
            h.close()
        fh = logging.FileHandler(log_file, mode="w", encoding="utf-8")
        formatter = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s")
        fh.setFormatter(formatter)
        logger.addHandler(fh)

    @staticmethod
    def format_cli_summary(result: PipelineRunResult) -> str:
        """Format the human-readable terminal execution summary."""
        status = "SUCCESS" if result.consolidation.valid_records_count > 0 else "FAILED"
        lines = [
            "EDUCATION DATA VALIDATION TOOLKIT",
            "=================================",
            "",
            f"Input files detected:       {result.files_detected}",
            f"Files successfully read:    {result.files_read}",
            f"Total records:              {result.consolidation.total_records}",
            f"Valid records:              {result.consolidation.clean_records_count}",
            f"Records with errors:        {result.consolidation.records_with_errors_count:2d}",
            f"Records with warnings:      {result.consolidation.records_with_warnings_only_count:2d}",
            "",
            f"Validation rules executed:  {result.rules_executed:2d}",
            f"Errors detected:            {result.errors_detected:2d}",
            f"Warnings detected:          {result.warnings_detected:2d}",
            "",
            f"Consolidation:                {status}",
            "",
            "Generated files:",
            "- consolidated_data.xlsx",
            "- consolidated_data.csv",
            "- validation_report.xlsx",
            "- quality_summary.json",
            "- execution_log.txt",
            "",
            "Process completed.",
        ]
        return "\n".join(lines)
