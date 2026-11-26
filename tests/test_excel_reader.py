"""
Unit tests for ExcelReader: file discovery, sheet detection, missing sheet handling,
empty CSV handling, and row provenance preservation.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd
import pytest

from education_validator.config import ValidationConfig
from education_validator.excel_reader import ExcelReader


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "country_code": "CTA",
                "country_name": "Republic of Aurelia",
                "year": 2024,
                "institution_id": "CTA-SCH-1001",
                "institution_name": "Aurelia Academy 1",
                "region": "North",
                "education_level": "ISCED_1_PRIMARY",
                "total_enrollment": 500,
                "male_enrollment": 250,
                "female_enrollment": 250,
                "teachers_total": 20,
                "classrooms_total": 15,
                "age_appropriate_enrollment": 450,
                "school_age_population": 520,
            }
        ]
    )


def test_discover_and_read_valid_excel(tmp_path: Path) -> None:
    """Verify automatic discovery of .xlsx/.csv files and provenance tracking."""
    excel_file = tmp_path / "Country_Test.xlsx"
    with pd.ExcelWriter(excel_file, engine="openpyxl") as writer:
        _sample_df().to_excel(writer, sheet_name="education_data", index=False)

    # Create a temporary Excel lock file that must be ignored
    lock_file = tmp_path / "~$Country_Test.xlsx"
    lock_file.write_text("lock", encoding="utf-8")

    reader = ExcelReader(ValidationConfig())
    discovered = reader.discover_files(tmp_path)
    assert len(discovered) == 1
    assert discovered[0].name == "Country_Test.xlsx"

    res = reader.read_file(excel_file)
    assert res.success is True
    assert res.dataframe is not None
    assert len(res.dataframe) == 1
    assert res.dataframe.loc[0, "source_file"] == "Country_Test.xlsx"
    assert res.dataframe.loc[0, "sheet_name"] == "education_data"
    assert res.dataframe.loc[0, "source_excel_row"] == 2
    assert len(res.anomalies) == 0


def test_missing_expected_sheet_strict_and_fallback(tmp_path: Path) -> None:
    """Verify behavior when the expected 'education_data' sheet is absent."""
    excel_file = tmp_path / "Wrong_Sheet.xlsx"
    with pd.ExcelWriter(excel_file, engine="openpyxl") as writer:
        _sample_df().to_excel(writer, sheet_name="wrong_sheet_name", index=False)

    reader = ExcelReader(ValidationConfig())

    # Strict mode: blocking ERROR and dataframe is None
    strict_res = reader.read_file(excel_file, strict_sheet=True)
    assert strict_res.success is False
    assert strict_res.dataframe is None
    assert len(strict_res.anomalies) == 1
    assert strict_res.anomalies[0].rule_id == "MISSING_EXPECTED_SHEET"
    assert strict_res.anomalies[0].severity == "ERROR"

    # Non-strict fallback mode: reads first sheet and records anomaly
    fallback_res = reader.read_file(excel_file, strict_sheet=False)
    assert fallback_res.success is True
    assert fallback_res.dataframe is not None
    assert fallback_res.sheet_name == "wrong_sheet_name"
    assert any(a.rule_id == "MISSING_EXPECTED_SHEET" for a in fallback_res.anomalies)


def test_read_csv_and_empty_csv(tmp_path: Path) -> None:
    """Verify reading a valid CSV and handling an empty 0-byte CSV file."""
    valid_csv = tmp_path / "valid.csv"
    _sample_df().to_csv(valid_csv, index=False)

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("", encoding="utf-8")

    reader = ExcelReader(ValidationConfig())

    res_valid = reader.read_file(valid_csv)
    assert res_valid.success is True
    assert res_valid.dataframe is not None
    assert res_valid.dataframe.loc[0, "source_excel_row"] == 2

    res_empty = reader.read_file(empty_csv)
    assert res_empty.success is False
    assert any(a.rule_id == "EMPTY_DATASET" and a.severity == "ERROR" for a in res_empty.anomalies)


def test_missing_input_path_raises() -> None:
    reader = ExcelReader(ValidationConfig())
    with pytest.raises(FileNotFoundError):
        reader.discover_files("non_existent_directory_12345")
