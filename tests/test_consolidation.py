"""
Unit and integration tests for DataConsolidator, ReportGenerator, and ValidationPipeline:
- Two compatible files consolidated properly with full provenance
- Separation of Validated_Data vs Rejected_Data (with rejection reasons)
- End-to-end execution on the 3 synthetic country Excel files in `data/input/`
"""

from __future__ import annotations

import json
from pathlib import Path
import openpyxl
import pandas as pd

from education_validator.config import Anomaly, ValidationConfig
from education_validator.data_consolidator import DataConsolidator
from education_validator.pipeline import ValidationPipeline


def _make_clean_df(country_code: str, source_file: str) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country_code": country_code,
                "country_name": f"Country {country_code}",
                "year": 2024,
                "institution_id": f"{country_code}-1001",
                "institution_name": f"School 1 {country_code}",
                "region": "North",
                "education_level": "ISCED_1_PRIMARY",
                "total_enrollment": 400.0,
                "male_enrollment": 200.0,
                "female_enrollment": 200.0,
                "teachers_total": 16.0,
                "classrooms_total": 12.0,
                "age_appropriate_enrollment": 360.0,
                "school_age_population": 420.0,
                "female_enrollment_pct": 50.0,
                "student_teacher_ratio": 25.0,
                "gross_enrollment_rate": 95.24,
                "source_file": source_file,
                "sheet_name": "education_data",
                "source_excel_row": 2,
            },
            {
                "country_code": country_code,
                "country_name": f"Country {country_code}",
                "year": 2024,
                "institution_id": f"{country_code}-1002",
                "institution_name": f"School 2 {country_code}",
                "region": "South",
                "education_level": "ISCED_2_LOWER_SECONDARY",
                "total_enrollment": 300.0,
                "male_enrollment": 150.0,
                "female_enrollment": 150.0,
                "teachers_total": 15.0,
                "classrooms_total": 10.0,
                "age_appropriate_enrollment": 270.0,
                "school_age_population": 310.0,
                "female_enrollment_pct": 50.0,
                "student_teacher_ratio": 20.0,
                "gross_enrollment_rate": 96.77,
                "source_file": source_file,
                "sheet_name": "education_data",
                "source_excel_row": 3,
            },
        ]
    )


def test_two_compatible_files_consolidation_and_rejection_routing() -> None:
    """Two compatible DataFrames are consolidated; rows with ERRORs are routed to rejected_df."""
    df_a = _make_clean_df("CTA", "Country_A.xlsx")
    df_b = _make_clean_df("CTB", "Country_B.xlsx")

    anomalies = [
        # Blocking ERROR on Country_A.xlsx row 3
        Anomaly(
            source_file="Country_A.xlsx",
            sheet_name="education_data",
            excel_row=3,
            institution_id="CTA-1002",
            variable="total_enrollment",
            observed_value=300,
            rule_id="ENROLLMENT_CONSISTENCY",
            severity="ERROR",
            message="Total enrollment inconsistency.",
            suggestion="Check counts.",
        ),
        # Non-blocking WARNING on Country_B.xlsx row 2
        Anomaly(
            source_file="Country_B.xlsx",
            sheet_name="education_data",
            excel_row=2,
            institution_id="CTB-1001",
            variable="teachers_total",
            observed_value=16,
            rule_id="EXTREME_TEACHERS_COUNT",
            severity="WARNING",
            message="High teacher count.",
            suggestion="Review teacher count.",
        ),
    ]

    consolidator = DataConsolidator(ValidationConfig())
    res = consolidator.consolidate([df_a, df_b], anomalies)

    assert res.total_records == 4
    assert res.records_with_errors_count == 1
    assert res.records_with_warnings_only_count == 1
    assert res.clean_records_count == 2
    assert res.valid_records_count == 3  # 2 clean + 1 with non-blocking warning

    assert len(res.validated_df) == 3
    assert len(res.rejected_df) == 1
    assert res.rejected_df.loc[0, "institution_id"] == "CTA-1002"
    assert "ENROLLMENT_CONSISTENCY" in res.rejected_df.loc[0, "rejection_rules"]
    assert len(res.country_statistics_df) == 2


def test_full_end_to_end_pipeline_on_sample_workbooks(tmp_path: Path) -> None:
    """Run the full ValidationPipeline on the three synthetic country workbooks."""
    root_dir = Path(__file__).resolve().parents[1]
    input_dir = root_dir / "data" / "input"
    schema_path = root_dir / "data" / "reference" / "schema.json"

    config = ValidationConfig.from_files(schema_path=schema_path)
    pipeline = ValidationPipeline(config=config)
    result = pipeline.run(input_path=input_dir, output_dir=tmp_path)

    assert result.files_detected == 3
    assert result.files_read == 3
    assert result.consolidation.total_records == 450
    assert result.consolidation.clean_records_count == 421
    assert result.consolidation.records_with_errors_count == 18
    assert result.consolidation.records_with_warnings_only_count == 11

    # Check all 5 output files exist and are non-empty
    for key in (
        "consolidated_xlsx",
        "consolidated_csv",
        "validation_report_xlsx",
        "quality_summary_json",
        "execution_log_txt",
    ):
        assert key in result.output_files
        assert result.output_files[key].exists()
        assert result.output_files[key].stat().st_size > 0

    # Verify sheets inside validation_report.xlsx
    wb = openpyxl.load_workbook(result.output_files["validation_report_xlsx"], read_only=True)
    expected_sheets = {
        "Summary",
        "Errors",
        "Warnings",
        "Validated_Data",
        "Rejected_Data",
        "Country_Statistics",
    }
    assert expected_sheets.issubset(set(wb.sheetnames))
    wb.close()

    # Verify JSON summary structure
    summary_data = json.loads(result.output_files["quality_summary_json"].read_text(encoding="utf-8"))
    assert summary_data["execution_summary"]["total_records"] == 450
    assert summary_data["execution_summary"]["consolidation_status"] == "SUCCESS"
