"""
Unit tests for IndicatorCalculator:
- Female enrollment percentage: P_f = (N_f / N_total) * 100
- Student-teacher ratio: R_et = N_total / N_teachers
- Gross Enrollment Rate (GER / TBS): (N_total / school_age_population) * 100
  (including GER > 100% accepted without error)
- Zero denominator handling -> NaN indicator and INDICATOR_ZERO_DENOMINATOR WARNING
- Declared vs. recalculated indicator mismatch -> DECLARED_INDICATOR_MISMATCH WARNING
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from education_validator.config import ValidationConfig
from education_validator.indicator_calculator import IndicatorCalculator


def test_indicator_calculations_and_ger_over_100_percent() -> None:
    """
    Verify exact computation of female_enrollment_pct, student_teacher_ratio,
    and gross_enrollment_rate (including GER > 100% e.g. 110.0%).
    """
    df = pd.DataFrame(
        [
            {
                "source_file": "Country_A.xlsx",
                "sheet_name": "education_data",
                "source_excel_row": 2,
                "institution_id": "CTA-SCH-1001",
                "total_enrollment": 550.0,
                "male_enrollment": 275.0,
                "female_enrollment": 275.0,
                "teachers_total": 22.0,
                "classrooms_total": 11.0,
                "age_appropriate_enrollment": 440.0,
                "school_age_population": 500.0,  # GER = 550 / 500 * 100 = 110.0%
                "declared_female_pct": 50.0,
                "declared_student_teacher_ratio": 25.0,
                "declared_ger": 110.0,
            }
        ]
    )

    calc = IndicatorCalculator(ValidationConfig())
    res = calc.calculate_and_verify(df)

    row = res.dataframe.iloc[0]
    assert row["female_enrollment_pct"] == pytest.approx(50.0)
    assert row["student_teacher_ratio"] == pytest.approx(25.0)
    assert row["gross_enrollment_rate"] == pytest.approx(110.0)
    assert row["age_appropriate_share_pct"] == pytest.approx(80.0)
    assert row["students_per_classroom"] == pytest.approx(50.0)
    assert len(res.anomalies) == 0


def test_zero_denominator_is_uncalculable_and_flagged() -> None:
    """When teachers_total or school_age_population is 0, indicator is NaN and flagged as WARNING."""
    df = pd.DataFrame(
        [
            {
                "source_file": "Country_B.xlsx",
                "sheet_name": "education_data",
                "source_excel_row": 8,
                "institution_id": "CTB-INS-1005",
                "total_enrollment": 400.0,
                "male_enrollment": 200.0,
                "female_enrollment": 200.0,
                "teachers_total": 0.0,
                "classrooms_total": 10.0,
                "age_appropriate_enrollment": 360.0,
                "school_age_population": 0.0,
            }
        ]
    )

    calc = IndicatorCalculator(ValidationConfig())
    res = calc.calculate_and_verify(df)

    row = res.dataframe.iloc[0]
    assert np.isnan(row["student_teacher_ratio"])
    assert np.isnan(row["gross_enrollment_rate"])

    zero_warns = [a for a in res.anomalies if a.rule_id == "INDICATOR_ZERO_DENOMINATOR"]
    assert len(zero_warns) == 2
    assert {a.variable for a in zero_warns} == {"teachers_total", "school_age_population"}
    assert all(a.severity == "WARNING" for a in zero_warns)


def test_declared_vs_recalculated_indicator_mismatch() -> None:
    """Verify detection of a 7 percentage point discrepancy between declared (85%) and recalculated (78%)."""
    df = pd.DataFrame(
        [
            {
                "source_file": "Country_A.xlsx",
                "sheet_name": "education_data",
                "source_excel_row": 15,
                "institution_id": "CTA-SCH-1010",
                "total_enrollment": 500.0,
                "male_enrollment": 110.0,
                "female_enrollment": 390.0,  # 390 / 500 = 78.0%
                "teachers_total": 20.0,
                "classrooms_total": 15.0,
                "age_appropriate_enrollment": 450.0,
                "school_age_population": 520.0,
                "declared_female_pct": 85.0,  # Declared 85.0% vs 78.0% -> 7.0 pp mismatch
            }
        ]
    )

    calc = IndicatorCalculator(ValidationConfig())
    res = calc.calculate_and_verify(df)

    mismatches = [a for a in res.anomalies if a.rule_id == "DECLARED_INDICATOR_MISMATCH"]
    assert len(mismatches) == 1
    assert mismatches[0].variable == "declared_female_pct"
    assert mismatches[0].severity == "WARNING"
    assert "85.00" in mismatches[0].message and "78.00" in mismatches[0].message
