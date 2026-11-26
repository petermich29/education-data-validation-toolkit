"""
Automated Excel, CSV, and JSON report generator for the Education Data Validation Toolkit.

Produces:
- outputs/consolidated_data.xlsx
- outputs/consolidated_data.csv
- outputs/validation_report.xlsx (Sheets: Summary, Errors, Warnings, Validated_Data, Rejected_Data, Country_Statistics)
- outputs/quality_summary.json
- outputs/execution_log.txt
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
import pandas as pd

from .config import Anomaly
from .data_consolidator import ConsolidationResult


class ReportGenerator:
    """Generates styled Excel workbooks, CSV exports, and JSON quality summaries."""

    ANOMALY_COLUMNS = [
        "source_file",
        "sheet_name",
        "excel_row",
        "institution_id",
        "variable",
        "observed_value",
        "rule_id",
        "severity",
        "message",
        "suggestion",
    ]

    def generate_all(
        self,
        output_dir: Path | str,
        consolidation: ConsolidationResult,
        anomalies: list[Anomaly],
        files_detected: int,
        files_read: int,
        rules_executed: int,
    ) -> dict[str, Path]:
        """Write all required deliverables to `output_dir` and return their paths."""
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        consolidated_xlsx = out_path / "consolidated_data.xlsx"
        consolidated_csv = out_path / "consolidated_data.csv"
        validation_report_xlsx = out_path / "validation_report.xlsx"
        quality_summary_json = out_path / "quality_summary.json"

        # 1. Export consolidated_data.csv
        consolidation.validated_df.to_csv(consolidated_csv, index=False, encoding="utf-8")

        # 2. Export consolidated_data.xlsx
        with pd.ExcelWriter(consolidated_xlsx, engine="openpyxl") as writer:
            consolidation.validated_df.to_excel(writer, sheet_name="Validated_Data", index=False)
            consolidation.country_statistics_df.to_excel(writer, sheet_name="Country_Statistics", index=False)
        self._style_workbook(consolidated_xlsx)

        # 3. Partition anomalies into Errors and Warnings/Info DataFrames
        errors_list = [a.to_dict() for a in anomalies if a.severity == "ERROR"]
        warnings_list = [a.to_dict() for a in anomalies if a.severity in {"WARNING", "INFO"}]

        df_errors = (
            pd.DataFrame(errors_list, columns=self.ANOMALY_COLUMNS)
            if errors_list
            else pd.DataFrame(columns=self.ANOMALY_COLUMNS)
        )
        df_warnings = (
            pd.DataFrame(warnings_list, columns=self.ANOMALY_COLUMNS)
            if warnings_list
            else pd.DataFrame(columns=self.ANOMALY_COLUMNS)
        )

        # 4. Build Summary sheet DataFrame
        summary_df = self._build_summary_sheet_df(
            consolidation=consolidation,
            anomalies=anomalies,
            files_detected=files_detected,
            files_read=files_read,
            rules_executed=rules_executed,
        )

        # 5. Export validation_report.xlsx with all 6 sheets
        with pd.ExcelWriter(validation_report_xlsx, engine="openpyxl") as writer:
            summary_df.to_excel(writer, sheet_name="Summary", index=False)
            df_errors.to_excel(writer, sheet_name="Errors", index=False)
            df_warnings.to_excel(writer, sheet_name="Warnings", index=False)
            consolidation.validated_df.to_excel(writer, sheet_name="Validated_Data", index=False)
            consolidation.rejected_df.to_excel(writer, sheet_name="Rejected_Data", index=False)
            consolidation.country_statistics_df.to_excel(writer, sheet_name="Country_Statistics", index=False)
        self._style_workbook(validation_report_xlsx)

        # 6. Export quality_summary.json
        summary_payload = self._build_quality_summary_dict(
            consolidation=consolidation,
            anomalies=anomalies,
            files_detected=files_detected,
            files_read=files_read,
            rules_executed=rules_executed,
        )
        with quality_summary_json.open("w", encoding="utf-8") as f:
            json.dump(summary_payload, f, indent=2, ensure_ascii=False)

        return {
            "consolidated_xlsx": consolidated_xlsx,
            "consolidated_csv": consolidated_csv,
            "validation_report_xlsx": validation_report_xlsx,
            "quality_summary_json": quality_summary_json,
        }

    def _build_summary_sheet_df(
        self,
        consolidation: ConsolidationResult,
        anomalies: list[Anomaly],
        files_detected: int,
        files_read: int,
        rules_executed: int,
    ) -> pd.DataFrame:
        errors_count = sum(1 for a in anomalies if a.severity == "ERROR")
        warnings_count = sum(1 for a in anomalies if a.severity == "WARNING")
        info_count = sum(1 for a in anomalies if a.severity == "INFO")

        rows: list[dict[str, Any]] = [
            {"Category": "Execution Overview", "Metric": "Input files detected", "Value": files_detected},
            {"Category": "Execution Overview", "Metric": "Files successfully read", "Value": files_read},
            {"Category": "Execution Overview", "Metric": "Total records processed", "Value": consolidation.total_records},
            {
                "Category": "Record Quality Partition",
                "Metric": "Clean valid records (no errors, no warnings)",
                "Value": consolidation.clean_records_count,
            },
            {
                "Category": "Record Quality Partition",
                "Metric": "Valid records with non-blocking warnings",
                "Value": consolidation.records_with_warnings_only_count,
            },
            {
                "Category": "Record Quality Partition",
                "Metric": "Total consolidated valid records",
                "Value": consolidation.valid_records_count,
            },
            {
                "Category": "Record Quality Partition",
                "Metric": "Rejected records (with blocking errors)",
                "Value": consolidation.records_with_errors_count,
            },
            {"Category": "Validation Rules Summary", "Metric": "Validation rules executed", "Value": rules_executed},
            {"Category": "Validation Rules Summary", "Metric": "Total blocking errors detected", "Value": errors_count},
            {"Category": "Validation Rules Summary", "Metric": "Total warnings detected", "Value": warnings_count},
            {"Category": "Validation Rules Summary", "Metric": "Total informational notices", "Value": info_count},
        ]

        rule_counts = Counter((a.rule_id, a.severity) for a in anomalies)
        for (rule_id, severity), count in sorted(rule_counts.items()):
            rows.append(
                {
                    "Category": f"Anomalies by Rule ({severity})",
                    "Metric": rule_id,
                    "Value": count,
                }
            )

        return pd.DataFrame(rows)

    def _build_quality_summary_dict(
        self,
        consolidation: ConsolidationResult,
        anomalies: list[Anomaly],
        files_detected: int,
        files_read: int,
        rules_executed: int,
    ) -> dict[str, Any]:
        errors_count = sum(1 for a in anomalies if a.severity == "ERROR")
        warnings_count = sum(1 for a in anomalies if a.severity == "WARNING")
        info_count = sum(1 for a in anomalies if a.severity == "INFO")

        by_rule: dict[str, int] = dict(sorted(Counter(a.rule_id for a in anomalies).items()))
        by_file: dict[str, dict[str, int]] = {}
        for a in anomalies:
            if a.source_file not in by_file:
                by_file[a.source_file] = {"ERROR": 0, "WARNING": 0, "INFO": 0}
            by_file[a.source_file][a.severity] = by_file[a.source_file].get(a.severity, 0) + 1

        return {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "toolkit_version": "1.0.0",
            "execution_summary": {
                "input_files_detected": files_detected,
                "files_successfully_read": files_read,
                "total_records": consolidation.total_records,
                "valid_records_clean": consolidation.clean_records_count,
                "valid_records_with_warnings": consolidation.records_with_warnings_only_count,
                "consolidated_records_total": consolidation.valid_records_count,
                "records_with_errors": consolidation.records_with_errors_count,
                "records_with_warnings": consolidation.records_with_warnings_only_count,
                "validation_rules_executed": rules_executed,
                "errors_detected": errors_count,
                "warnings_detected": warnings_count,
                "info_detected": info_count,
                "consolidation_status": "SUCCESS" if consolidation.valid_records_count > 0 else "EMPTY",
            },
            "anomalies_by_rule": by_rule,
            "anomalies_by_file": by_file,
            "country_statistics": consolidation.country_statistics_df.to_dict(orient="records"),
        }

    @staticmethod
    def _style_workbook(filepath: Path) -> None:
        """Apply clean header formatting, freeze panes, and auto-fit column widths."""
        wb = openpyxl.load_workbook(filepath)
        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        error_fill = PatternFill(start_color="8B0000", end_color="8B0000", fill_type="solid")
        warn_fill = PatternFill(start_color="B45F06", end_color="B45F06", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, name="Calibri", size=11)

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            ws.freeze_panes = "A2"
            fill = header_fill
            if sheet_name == "Errors" or sheet_name == "Rejected_Data":
                fill = error_fill
            elif sheet_name == "Warnings":
                fill = warn_fill

            for cell in ws[1]:
                cell.fill = fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")

            for col in ws.columns:
                max_len = max(len(str(cell.value or "")) for cell in col)
                col_letter = col[0].column_letter
                ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 48)

        wb.save(filepath)
