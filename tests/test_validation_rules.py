"""
Unit tests for statistical and domain validation rules and duplicate detection:
- Negative enrollment / resource counts -> ERROR
- Total != male + female -> ENROLLMENT_CONSISTENCY ERROR
- Age-appropriate enrollment > total enrollment -> AGE_ENROLLMENT_EXCEEDS_TOTAL ERROR
- Missing identifiers and critical metrics -> ERROR (not replaced with 0)
- Exact and conflicting duplicates on logical key -> ERROR
- Repeated institution_id across years/levels -> allowed (or WARNING if region conflicts)
- Invalid categories and age groups -> ERROR / WARNING
- Extreme outliers and YoY swings -> WARNING (without deleting rows)
"""

from __future__ import annotations

import pandas as pd
import pytest

from education_validator.config import ValidationConfig
from education_validator.data_cleaner import DataCleaner
from education_validator.duplicate_detector import DuplicateDetector
from education_validator.validation_rules import (
    ValidationRuleEngine,
    validate_enrollment_consistency,
)


def _base_row(**overrides) -> dict:
    base = {
        "country_code": "CTA",
        "country_name": "Republic of Aurelia",
        "year": 2024,
        "institution_id": "CTA-SCH-1001",
        "institution_name": "Aurelia Public Academy #01",
        "region": "North",
        "education_level": "ISCED_1_PRIMARY",
        "age_group": "6-11",
        "total_enrollment": 500,
        "male_enrollment": 250,
        "female_enrollment": 250,
        "teachers_total": 20,
        "classrooms_total": 16,
        "age_appropriate_enrollment": 450,
        "school_age_population": 520,
    }
    base.update(overrides)
    return base


def test_standalone_validate_enrollment_consistency() -> None:
    """Verify the standalone validate_enrollment_consistency function matches specification examples."""
    df = pd.DataFrame(
        [
            {"total_enrollment": 500, "male_enrollment": 250, "female_enrollment": 250},
            {"total_enrollment": 500, "male_enrollment": 300, "female_enrollment": 200},
            {"total_enrollment": 500, "male_enrollment": 280, "female_enrollment": 190},
            {"total_enrollment": 500, "male_enrollment": 550, "female_enrollment": 100},
        ]
    )
    errors = validate_enrollment_consistency(df)
    assert len(errors) == 2
    assert errors[0]["row"] == 4
    assert errors[0]["observed_total"] == 500
    assert errors[0]["calculated_total"] == 470
    assert errors[1]["row"] == 5
    assert errors[1]["observed_total"] == 500
    assert errors[1]["calculated_total"] == 650

    with pytest.raises(ValueError, match="Missing columns"):
        validate_enrollment_consistency(pd.DataFrame([{"total_enrollment": 100}]))


def test_negative_values_and_enrollment_inconsistency() -> None:
    """Negative counts and total != male + female are flagged as blocking ERRORs."""
    df = pd.DataFrame(
        [
            _base_row(male_enrollment=-20, total_enrollment=230, female_enrollment=250),
            _base_row(institution_id="CTA-SCH-1002", total_enrollment=500, male_enrollment=280, female_enrollment=190),
        ]
    )
    cfg = ValidationConfig()
    clean_res = DataCleaner(cfg).clean(df)
    anomalies = ValidationRuleEngine(cfg).validate(clean_res.dataframe, clean_res.type_error_cells)

    neg_errors = [a for a in anomalies if a.rule_id == "NEGATIVE_VALUE"]
    assert len(neg_errors) == 1
    assert neg_errors[0].excel_row == 2
    assert neg_errors[0].severity == "ERROR"

    cons_errors = [a for a in anomalies if a.rule_id == "ENROLLMENT_CONSISTENCY"]
    assert len(cons_errors) == 1
    assert cons_errors[0].excel_row == 3
    assert cons_errors[0].severity == "ERROR"


def test_missing_values_not_replaced_by_zero() -> None:
    """Missing identifiers, critical enrollments, and optional fields are distinguished properly."""
    df = pd.DataFrame(
        [
            _base_row(institution_id=None),
            _base_row(institution_id="CTA-SCH-1002", total_enrollment=None),
            _base_row(institution_id="CTA-SCH-1003", region=None),
        ]
    )
    cfg = ValidationConfig()
    clean_res = DataCleaner(cfg).clean(df)
    # Ensure total_enrollment was not turned into 0
    assert pd.isna(clean_res.dataframe.loc[1, "total_enrollment"])

    anomalies = ValidationRuleEngine(cfg).validate(clean_res.dataframe, clean_res.type_error_cells)
    by_row = {a.excel_row: a for a in anomalies}

    assert by_row[2].rule_id == "MISSING_IDENTIFIER"
    assert by_row[2].severity == "ERROR"
    assert by_row[3].rule_id == "MISSING_CRITICAL_VALUE"
    assert by_row[3].severity == "ERROR"
    assert by_row[4].rule_id == "MISSING_OPTIONAL_VALUE"
    assert by_row[4].severity == "WARNING"


def test_duplicate_detection_exact_conflicting_and_legitimate() -> None:
    """
    Logical key: country_code + year + institution_id + education_level.
    - Same key & same metrics -> EXACT_DUPLICATE (ERROR)
    - Same key & different metrics -> CONFLICTING_DUPLICATE (ERROR)
    - Same institution_id in different year or education_level -> legitimate (no duplicate error)
    - Same institution_id reported in conflicting regions -> INSTITUTION_METADATA_INCONSISTENCY (WARNING)
    """
    df = pd.DataFrame(
        [
            _base_row(institution_id="CTA-SCH-1001", year=2023, total_enrollment=500, male_enrollment=250, female_enrollment=250),
            # Exact duplicate of row 2
            _base_row(institution_id="CTA-SCH-1001", year=2023, total_enrollment=500, male_enrollment=250, female_enrollment=250),
            # Conflicting duplicate of row 2
            _base_row(institution_id="CTA-SCH-1001", year=2023, total_enrollment=540, male_enrollment=270, female_enrollment=270),
            # Legitimate repetition in year 2024, but different region -> metadata warning only
            _base_row(institution_id="CTA-SCH-1001", year=2024, region="South"),
        ]
    )
    cfg = ValidationConfig()
    clean_res = DataCleaner(cfg).clean(df)
    dups = DuplicateDetector(cfg).detect(clean_res.dataframe)

    exact = [a for a in dups if a.rule_id == "EXACT_DUPLICATE"]
    conflicting = [a for a in dups if a.rule_id == "CONFLICTING_DUPLICATE"]
    meta_warn = [a for a in dups if a.rule_id == "INSTITUTION_METADATA_INCONSISTENCY"]

    assert len(exact) == 1 and exact[0].excel_row == 3 and exact[0].severity == "ERROR"
    assert len(conflicting) == 1 and conflicting[0].excel_row == 4 and conflicting[0].severity == "ERROR"
    assert len(meta_warn) == 1 and meta_warn[0].excel_row == 5 and meta_warn[0].severity == "WARNING"


def test_age_bounds_and_category_validations() -> None:
    """Check age_appropriate_enrollment > total, invalid age_group, invalid education_level, unknown region."""
    df = pd.DataFrame(
        [
            _base_row(institution_id="CTA-SCH-1001", total_enrollment=400, male_enrollment=200, female_enrollment=200, age_appropriate_enrollment=450),
            _base_row(institution_id="CTA-SCH-1002", education_level="ISCED_1_PRIMARY", age_group="15-17"),
            _base_row(institution_id="CTA-SCH-1003", education_level="INVALID_LEVEL"),
            _base_row(institution_id="CTA-SCH-1004", region="Mars_Colony"),
        ]
    )
    cfg = ValidationConfig()
    clean_res = DataCleaner(cfg).clean(df)
    anomalies = ValidationRuleEngine(cfg).validate(clean_res.dataframe, clean_res.type_error_cells)

    rule_map = {(a.excel_row, a.rule_id): a.severity for a in anomalies}
    assert rule_map[(2, "AGE_ENROLLMENT_EXCEEDS_TOTAL")] == "ERROR"
    assert rule_map[(3, "INVALID_AGE_GROUP")] == "ERROR"
    assert rule_map[(4, "INVALID_EDUCATION_LEVEL")] == "ERROR"
    assert rule_map[(5, "UNKNOWN_REGION_CATEGORY")] == "WARNING"


def test_outliers_and_yoy_variation_flagged_as_warnings_not_deleted() -> None:
    """Extreme values and YoY variation > 50% must be flagged as WARNING without deleting rows."""
    df = pd.DataFrame(
        [
            # Extreme enrollment (> 5000) and extreme student-teacher ratio (6000 / 50 = 120 > 75)
            _base_row(
                institution_id="CTA-SCH-2001",
                year=2023,
                total_enrollment=6000,
                male_enrollment=3000,
                female_enrollment=3000,
                teachers_total=50,
                classrooms_total=120,
                age_appropriate_enrollment=5500,
                school_age_population=6500,
            ),
            # YoY variation check: institution 2002 jumps from 400 in 2023 to 700 in 2024 (+75%)
            _base_row(
                institution_id="CTA-SCH-2002",
                year=2023,
                total_enrollment=400,
                male_enrollment=200,
                female_enrollment=200,
                age_appropriate_enrollment=350,
            ),
            _base_row(
                institution_id="CTA-SCH-2002",
                year=2024,
                total_enrollment=700,
                male_enrollment=350,
                female_enrollment=350,
                age_appropriate_enrollment=600,
                school_age_population=750,
            ),
        ]
    )
    cfg = ValidationConfig()
    clean_res = DataCleaner(cfg).clean(df)
    anomalies = ValidationRuleEngine(cfg).validate(clean_res.dataframe, clean_res.type_error_cells)

    assert len(clean_res.dataframe) == 3  # No automatic deletion
    rules = {a.rule_id for a in anomalies}
    assert "EXTREME_ENROLLMENT" in rules
    assert "EXTREME_STUDENT_TEACHER_RATIO" in rules
    assert "ABNORMAL_YOY_VARIATION" in rules
    assert all(a.severity == "WARNING" for a in anomalies)
