"""
Unit tests for SchemaValidator and DataCleaner:
- File with all required columns -> structure accepted
- File missing `institution_id` -> blocking structural error
- Columns in different order -> accepted and reordered canonically
- Misspelled or aliased column headers -> mapped with WARNING
- Unexpected extra columns -> flagged with INFO
- Empty DataFrame -> flagged with EMPTY_DATASET ERROR
- Safe numeric parsing of strings with spaces/commas vs invalid text strings
"""

from __future__ import annotations

import pandas as pd

from education_validator.config import ValidationConfig
from education_validator.data_cleaner import DataCleaner
from education_validator.schema_validator import SchemaValidator


def _full_valid_record() -> dict:
    return {
        "country_code": "CTA",
        "country_name": "Republic of Aurelia",
        "year": 2024,
        "institution_id": "CTA-SCH-1001",
        "institution_name": "Aurelia Public Academy #01",
        "region": "North",
        "education_level": "ISCED_1_PRIMARY",
        "total_enrollment": 500,
        "male_enrollment": 250,
        "female_enrollment": 250,
        "teachers_total": 20,
        "classrooms_total": 16,
        "age_appropriate_enrollment": 450,
        "school_age_population": 520,
    }


def test_complete_schema_accepted() -> None:
    """A DataFrame containing all required columns is accepted with no errors."""
    df = pd.DataFrame([_full_valid_record()])
    validator = SchemaValidator(ValidationConfig())
    res = validator.validate(df, source_file="Country_A.xlsx")

    assert res.is_valid is True
    assert res.missing_required_columns == []
    assert len(res.anomalies) == 0


def test_missing_institution_id_triggers_structural_error() -> None:
    """A file missing `institution_id` must be rejected with MISSING_REQUIRED_COLUMN."""
    rec = _full_valid_record()
    del rec["institution_id"]
    df = pd.DataFrame([rec])

    validator = SchemaValidator(ValidationConfig())
    res = validator.validate(df, source_file="Broken.xlsx")

    assert res.is_valid is False
    assert "institution_id" in res.missing_required_columns
    errors = [a for a in res.anomalies if a.rule_id == "MISSING_REQUIRED_COLUMN" and a.severity == "ERROR"]
    assert len(errors) == 1
    assert errors[0].variable == "institution_id"


def test_shuffled_columns_and_aliases_and_extra_columns() -> None:
    """Columns in reversed order, aliased/misspelled headers, and extra columns are handled properly."""
    rec = _full_valid_record()
    # Replace 'institution_id' with alias 'school_id' and 'total_enrollment' with fuzzy typo 'total_enrolment'
    rec["school_id"] = rec.pop("institution_id")
    rec["total_enrolment"] = rec.pop("total_enrollment")
    rec["unexpected_notes"] = "extra col"

    # Reverse column order
    reversed_keys = list(reversed(list(rec.keys())))
    shuffled_df = pd.DataFrame([{k: rec[k] for k in reversed_keys}])

    validator = SchemaValidator(ValidationConfig())
    res = validator.validate(shuffled_df, source_file="Shuffled.xlsx")

    assert res.is_valid is True
    assert res.column_mapping["school_id"] == "institution_id"
    assert res.column_mapping["total_enrolment"] == "total_enrollment"
    assert "unexpected_notes" in res.extra_columns
    assert any(a.rule_id == "MISSPELLED_COLUMN_NAME" and a.severity == "WARNING" for a in res.anomalies)
    assert any(a.rule_id == "UNEXPECTED_EXTRA_COLUMN" for a in res.anomalies)

    cleaner = DataCleaner(ValidationConfig())
    clean_res = cleaner.clean(shuffled_df, column_mapping=res.column_mapping)
    assert "institution_id" in clean_res.dataframe.columns
    assert "total_enrollment" in clean_res.dataframe.columns
    assert clean_res.dataframe.loc[0, "total_enrollment"] == 500.0


def test_empty_dataframe_flagged() -> None:
    """An empty DataFrame with 0 rows triggers EMPTY_DATASET error."""
    df = pd.DataFrame(columns=list(_full_valid_record().keys()))
    validator = SchemaValidator(ValidationConfig())
    res = validator.validate(df, source_file="Empty.xlsx")

    assert res.is_valid is False
    assert any(a.rule_id == "EMPTY_DATASET" and a.severity == "ERROR" for a in res.anomalies)


def test_data_cleaner_numeric_strings_and_invalid_types() -> None:
    """
    Verify that DataCleaner safely parses numbers formatted as strings ('1,200', ' 450 '),
    normalizes education level aliases ('Primary' -> 'ISCED_1_PRIMARY'),
    never replaces missing values with 0, and flags unparseable text ('approx 300').
    """
    r1 = _full_valid_record()
    r1["total_enrollment"] = " 1,200 "
    r1["male_enrollment"] = "600"
    r1["female_enrollment"] = "600"
    r1["education_level"] = "Primary"
    r1["region"] = "   "  # Whitespace-only -> becomes None, not 0

    r2 = _full_valid_record()
    r2["total_enrollment"] = "approx 300"
    r2["year"] = "202X"

    df = pd.DataFrame([r1, r2])
    cleaner = DataCleaner(ValidationConfig())
    res = cleaner.clean(df)

    # Row 1 cleanly parsed
    assert res.dataframe.loc[0, "total_enrollment"] == 1200.0
    assert res.dataframe.loc[0, "education_level"] == "ISCED_1_PRIMARY"
    assert res.dataframe.loc[0, "region"] is None

    # Row 2 type errors caught
    assert pd.isna(res.dataframe.loc[1, "total_enrollment"])
    assert pd.isna(res.dataframe.loc[1, "year"])
    rule_ids = {a.rule_id for a in res.anomalies}
    assert "INVALID_DATA_TYPE" in rule_ids
    assert "INVALID_YEAR_FORMAT" in rule_ids
