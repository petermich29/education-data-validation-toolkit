"""
Statistical, demographic, and domain validation rules for educational datasets.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from .config import Anomaly, ValidationConfig


def validate_enrollment_consistency(df: pd.DataFrame) -> list[dict[str, Any]]:
    """
    Verify consistency between total, male, and female enrollments:
        N_total = N_male + N_female

    Returns a list of error dictionaries compatible with standalone inspection
    as well as pipeline reporting.
    """
    required = [
        "total_enrollment",
        "male_enrollment",
        "female_enrollment",
    ]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    errors: list[dict[str, Any]] = []
    for index, row in df.iterrows():
        total = row["total_enrollment"]
        male = row["male_enrollment"]
        female = row["female_enrollment"]

        if pd.isna(total) or pd.isna(male) or pd.isna(female):
            continue

        try:
            total_num = float(total)
            male_num = float(male)
            female_num = float(female)
        except (TypeError, ValueError):
            continue

        if total_num != male_num + female_num:
            excel_row = (
                int(row["source_excel_row"])
                if "source_excel_row" in df.columns and pd.notna(row.get("source_excel_row"))
                else int(index) + 2
            )
            errors.append(
                {
                    "row": excel_row,
                    "rule": "ENROLLMENT_CONSISTENCY",
                    "observed_total": int(total_num) if total_num.is_integer() else total_num,
                    "calculated_total": int(male_num + female_num)
                    if (male_num + female_num).is_integer()
                    else (male_num + female_num),
                    "message": "Total enrollment differs from male + female enrollment",
                }
            )

    return errors


class ValidationRuleEngine:
    """
    Executes configurable domain validation rules across normalized educational datasets:
    - Missing value checks (identifiers, critical metrics, optional attributes)
    - Year range checks
    - Non-negative count checks
    - Enrollment consistency (total == male + female)
    - Age-appropriate enrollment upper-bound checks (<= total_enrollment)
    - Teacher & classroom operational coherence
    - Classification & category checks (country_code, education_level, region, age_group)
    - Statistical outlier & suspicious rate detection (without automatic deletion)
    - Year-over-year (YoY) enrollment variation checks
    """

    NUMERIC_COUNT_COLUMNS = [
        "total_enrollment",
        "male_enrollment",
        "female_enrollment",
        "teachers_total",
        "classrooms_total",
        "age_appropriate_enrollment",
        "school_age_population",
    ]

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()

    def validate(
        self,
        df: pd.DataFrame,
        type_error_cells: set[tuple[int, str]] | None = None,
    ) -> list[Anomaly]:
        """Run all enabled validation rules on `df` and return detected anomalies."""
        type_errors = type_error_cells or set()
        anomalies: list[Anomaly] = []

        for idx, row in df.iterrows():
            excel_row = (
                int(row["source_excel_row"])
                if "source_excel_row" in df.columns and pd.notna(row.get("source_excel_row"))
                else int(idx) + 2
            )
            source_file = str(row.get("source_file", "unknown"))
            sheet_name = str(row.get("sheet_name", "education_data"))
            inst_id = str(row["institution_id"]) if pd.notna(row.get("institution_id")) else None

            # 1. Missing values check (never replace with zero)
            anomalies.extend(
                self._check_missing_values(row, excel_row, source_file, sheet_name, inst_id, type_errors)
            )

            # 2. Year range check
            anomalies.extend(
                self._check_year_range(row, excel_row, source_file, sheet_name, inst_id, type_errors)
            )

            # 3. Non-negative values check
            anomalies.extend(
                self._check_non_negative(row, excel_row, source_file, sheet_name, inst_id)
            )

            # 4. Enrollment consistency: total == male + female
            anomalies.extend(
                self._check_enrollment_consistency(row, excel_row, source_file, sheet_name, inst_id)
            )

            # 5. Age-appropriate enrollment <= total_enrollment
            anomalies.extend(
                self._check_age_enrollment_bounds(row, excel_row, source_file, sheet_name, inst_id)
            )

            # 6. Teacher & classroom operational coherence
            anomalies.extend(
                self._check_teacher_classroom_coherence(row, excel_row, source_file, sheet_name, inst_id)
            )

            # 7. Category & nomenclature validation (country, level, region, age_group)
            anomalies.extend(
                self._check_categories_and_age_group(row, excel_row, source_file, sheet_name, inst_id)
            )

            # 8. Statistical outliers (flagged as WARNING, never auto-deleted)
            anomalies.extend(
                self._check_row_outliers(row, excel_row, source_file, sheet_name, inst_id)
            )

        # 9. Year-over-Year (YoY) variation check across consecutive years
        if self.config.is_rule_enabled("yoy_variation_check", True):
            anomalies.extend(self._check_yoy_variation(df))

        return anomalies

    def _check_missing_values(
        self,
        row: pd.Series,
        excel_row: int,
        source_file: str,
        sheet_name: str,
        inst_id: str | None,
        type_errors: set[tuple[int, str]],
    ) -> list[Anomaly]:
        found: list[Anomaly] = []

        if self.config.is_rule_enabled("check_missing_identifiers", True):
            for col in self.config.critical_identifier_columns:
                if col in row.index and (excel_row, col) not in type_errors:
                    if pd.isna(row[col]) or str(row[col]).strip() == "":
                        rule_id = "MISSING_IDENTIFIER"
                        found.append(
                            Anomaly(
                                source_file=source_file,
                                sheet_name=sheet_name,
                                excel_row=excel_row,
                                institution_id=inst_id,
                                variable=col,
                                observed_value=None,
                                rule_id=rule_id,
                                severity=self.config.get_severity(rule_id, "ERROR"),
                                message=f"Mandatory identifier '{col}' is missing at row {excel_row}.",
                                suggestion=f"Provide a valid '{col}' value; missing identifiers cannot be imputed.",
                            )
                        )

        if self.config.is_rule_enabled("check_missing_metrics", True):
            for col in self.config.critical_metric_columns:
                if col in row.index and (excel_row, col) not in type_errors:
                    if pd.isna(row[col]):
                        rule_id = "MISSING_CRITICAL_VALUE"
                        found.append(
                            Anomaly(
                                source_file=source_file,
                                sheet_name=sheet_name,
                                excel_row=excel_row,
                                institution_id=inst_id,
                                variable=col,
                                observed_value=None,
                                rule_id=rule_id,
                                severity=self.config.get_severity(rule_id, "ERROR"),
                                message=(
                                    f"Critical enrollment figure '{col}' is missing at row {excel_row} "
                                    "(not replaced by zero)."
                                ),
                                suggestion=f"Obtain the official '{col}' count from the reporting institution.",
                            )
                        )

            for col in ["region", "institution_name", "teachers_total", "classrooms_total"]:
                if col in row.index and (excel_row, col) not in type_errors:
                    if pd.isna(row[col]) or (isinstance(row[col], str) and row[col].strip() == ""):
                        rule_id = "MISSING_OPTIONAL_VALUE"
                        found.append(
                            Anomaly(
                                source_file=source_file,
                                sheet_name=sheet_name,
                                excel_row=excel_row,
                                institution_id=inst_id,
                                variable=col,
                                observed_value=None,
                                rule_id=rule_id,
                                severity=self.config.get_severity(rule_id, "WARNING"),
                                message=f"Secondary attribute '{col}' is missing at row {excel_row}.",
                                suggestion=f"Complete '{col}' if available in national administrative records.",
                            )
                        )

        return found

    def _check_year_range(
        self,
        row: pd.Series,
        excel_row: int,
        source_file: str,
        sheet_name: str,
        inst_id: str | None,
        type_errors: set[tuple[int, str]],
    ) -> list[Anomaly]:
        if "year" not in row.index or (excel_row, "year") in type_errors or pd.isna(row["year"]):
            return []

        yr = int(row["year"])
        min_yr = int(self.config.thresholds.get("min_year", 2015))
        max_yr = int(self.config.thresholds.get("max_year", 2026))
        if yr < min_yr or yr > max_yr:
            rule_id = "YEAR_OUT_OF_RANGE"
            return [
                Anomaly(
                    source_file=source_file,
                    sheet_name=sheet_name,
                    excel_row=excel_row,
                    institution_id=inst_id,
                    variable="year",
                    observed_value=yr,
                    rule_id=rule_id,
                    severity=self.config.get_severity(rule_id, "ERROR"),
                    message=f"School year {yr} is outside the valid collection window [{min_yr}, {max_yr}].",
                    suggestion=f"Verify whether year '{yr}' is a typographical error.",
                )
            ]
        return []

    def _check_non_negative(
        self,
        row: pd.Series,
        excel_row: int,
        source_file: str,
        sheet_name: str,
        inst_id: str | None,
    ) -> list[Anomaly]:
        if not self.config.is_rule_enabled("non_negative_values", True):
            return []

        found: list[Anomaly] = []
        for col in self.NUMERIC_COUNT_COLUMNS:
            if col in row.index and pd.notna(row[col]):
                val = float(row[col])
                if val < 0:
                    rule_id = "NEGATIVE_VALUE"
                    found.append(
                        Anomaly(
                            source_file=source_file,
                            sheet_name=sheet_name,
                            excel_row=excel_row,
                            institution_id=inst_id,
                            variable=col,
                            observed_value=int(val) if val.is_integer() else val,
                            rule_id=rule_id,
                            severity=self.config.get_severity(rule_id, "ERROR"),
                            message=f"Negative value ({int(val) if val.is_integer() else val}) in '{col}' is invalid.",
                            suggestion=f"Correct '{col}' to a non-negative integer.",
                        )
                    )
        return found

    def _check_enrollment_consistency(
        self,
        row: pd.Series,
        excel_row: int,
        source_file: str,
        sheet_name: str,
        inst_id: str | None,
    ) -> list[Anomaly]:
        if not self.config.is_rule_enabled("enrollment_consistency", True):
            return []

        cols = ("total_enrollment", "male_enrollment", "female_enrollment")
        if not all(c in row.index and pd.notna(row[c]) for c in cols):
            return []

        total = float(row["total_enrollment"])
        male = float(row["male_enrollment"])
        female = float(row["female_enrollment"])

        # Skip if any component is negative (already flagged by NEGATIVE_VALUE)
        if total < 0 or male < 0 or female < 0:
            return []

        expected_sum = male + female
        if total != expected_sum:
            rule_id = "ENROLLMENT_CONSISTENCY"
            diff = total - expected_sum
            return [
                Anomaly(
                    source_file=source_file,
                    sheet_name=sheet_name,
                    excel_row=excel_row,
                    institution_id=inst_id,
                    variable="total_enrollment",
                    observed_value=int(total),
                    rule_id=rule_id,
                    severity=self.config.get_severity(rule_id, "ERROR"),
                    message=(
                        f"Total enrollment ({int(total)}) does not equal male ({int(male)}) + "
                        f"female ({int(female)}) = {int(expected_sum)} (discrepancy: {int(diff):+d})."
                    ),
                    suggestion="Re-verify gender-disaggregated and total enrollment counts.",
                )
            ]
        return []

    def _check_age_enrollment_bounds(
        self,
        row: pd.Series,
        excel_row: int,
        source_file: str,
        sheet_name: str,
        inst_id: str | None,
    ) -> list[Anomaly]:
        if not self.config.is_rule_enabled("age_enrollment_bounds", True):
            return []

        if "age_appropriate_enrollment" not in row.index or "total_enrollment" not in row.index:
            return []
        if pd.isna(row["age_appropriate_enrollment"]) or pd.isna(row["total_enrollment"]):
            return []

        age_app = float(row["age_appropriate_enrollment"])
        total = float(row["total_enrollment"])
        if age_app < 0 or total < 0:
            return []

        if age_app > total:
            rule_id = "AGE_ENROLLMENT_EXCEEDS_TOTAL"
            return [
                Anomaly(
                    source_file=source_file,
                    sheet_name=sheet_name,
                    excel_row=excel_row,
                    institution_id=inst_id,
                    variable="age_appropriate_enrollment",
                    observed_value=int(age_app),
                    rule_id=rule_id,
                    severity=self.config.get_severity(rule_id, "ERROR"),
                    message=(
                        f"Age-appropriate enrollment ({int(age_app)}) exceeds total enrollment ({int(total)})."
                    ),
                    suggestion="Ensure age-appropriate enrollment is a subset of total enrolled students.",
                )
            ]
        return []

    def _check_teacher_classroom_coherence(
        self,
        row: pd.Series,
        excel_row: int,
        source_file: str,
        sheet_name: str,
        inst_id: str | None,
    ) -> list[Anomaly]:
        if not self.config.is_rule_enabled("teacher_classroom_coherence", True):
            return []

        found: list[Anomaly] = []
        total = float(row["total_enrollment"]) if "total_enrollment" in row.index and pd.notna(row["total_enrollment"]) else 0.0
        if total <= 0:
            return found

        if "teachers_total" in row.index and pd.notna(row["teachers_total"]):
            teachers = float(row["teachers_total"])
            if teachers == 0:
                rule_id = "ZERO_TEACHERS_WITH_ENROLLMENT"
                found.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=excel_row,
                        institution_id=inst_id,
                        variable="teachers_total",
                        observed_value=0,
                        rule_id=rule_id,
                        severity=self.config.get_severity(rule_id, "WARNING"),
                        message=(
                            f"Institution reports {int(total)} enrolled students but 0 teachers."
                        ),
                        suggestion="Verify whether teacher counts were omitted and erroneously entered as 0.",
                    )
                )

        if "classrooms_total" in row.index and pd.notna(row["classrooms_total"]):
            classrooms = float(row["classrooms_total"])
            if classrooms == 0:
                rule_id = "ZERO_CLASSROOMS_WITH_ENROLLMENT"
                found.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=excel_row,
                        institution_id=inst_id,
                        variable="classrooms_total",
                        observed_value=0,
                        rule_id=rule_id,
                        severity=self.config.get_severity(rule_id, "WARNING"),
                        message=(
                            f"Institution reports {int(total)} enrolled students but 0 classrooms."
                        ),
                        suggestion="Confirm whether physical classroom counts are missing.",
                    )
                )

        return found

    def _check_categories_and_age_group(
        self,
        row: pd.Series,
        excel_row: int,
        source_file: str,
        sheet_name: str,
        inst_id: str | None,
    ) -> list[Anomaly]:
        found: list[Anomaly] = []
        countries_cfg = self.config.classifications.get("countries", {})
        levels_cfg = self.config.classifications.get("education_levels", {})
        allowed_age_groups = set(self.config.classifications.get("allowed_age_groups", []))

        country_code = str(row["country_code"]) if "country_code" in row.index and pd.notna(row["country_code"]) else None
        edu_level = str(row["education_level"]) if "education_level" in row.index and pd.notna(row["education_level"]) else None
        region = str(row["region"]) if "region" in row.index and pd.notna(row["region"]) else None
        age_group = str(row["age_group"]) if "age_group" in row.index and pd.notna(row["age_group"]) else None

        if self.config.is_rule_enabled("category_validation", True):
            if country_code and countries_cfg and country_code not in countries_cfg:
                rule_id = "UNKNOWN_COUNTRY_CODE"
                found.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=excel_row,
                        institution_id=inst_id,
                        variable="country_code",
                        observed_value=country_code,
                        rule_id=rule_id,
                        severity=self.config.get_severity(rule_id, "ERROR"),
                        message=(
                            f"Country code '{country_code}' is not registered in reference classifications. "
                            f"Allowed codes: {list(countries_cfg.keys())}."
                        ),
                        suggestion="Use an authorized ISO/reference country code.",
                    )
                )

            if edu_level and levels_cfg and edu_level not in levels_cfg:
                rule_id = "INVALID_EDUCATION_LEVEL"
                found.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=excel_row,
                        institution_id=inst_id,
                        variable="education_level",
                        observed_value=edu_level,
                        rule_id=rule_id,
                        severity=self.config.get_severity(rule_id, "ERROR"),
                        message=(
                            f"Education level '{edu_level}' is not in the ISCED reference nomenclature "
                            f"({list(levels_cfg.keys())})."
                        ),
                        suggestion="Map the education level to a valid ISCED category.",
                    )
                )

            if region and country_code and country_code in countries_cfg:
                allowed_regions = set(countries_cfg[country_code].get("regions", []))
                if allowed_regions and region not in allowed_regions:
                    rule_id = "UNKNOWN_REGION_CATEGORY"
                    found.append(
                        Anomaly(
                            source_file=source_file,
                            sheet_name=sheet_name,
                            excel_row=excel_row,
                            institution_id=inst_id,
                            variable="region",
                            observed_value=region,
                            rule_id=rule_id,
                            severity=self.config.get_severity(rule_id, "WARNING"),
                            message=(
                                f"Region '{region}' is not in the official administrative region list "
                                f"for country '{country_code}'."
                            ),
                            suggestion=f"Verify region spelling against allowed regions: {sorted(allowed_regions)}.",
                        )
                    )

        if self.config.is_rule_enabled("age_group_validation", True) and age_group:
            if allowed_age_groups and age_group not in allowed_age_groups:
                rule_id = "INVALID_AGE_GROUP"
                found.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=excel_row,
                        institution_id=inst_id,
                        variable="age_group",
                        observed_value=age_group,
                        rule_id=rule_id,
                        severity=self.config.get_severity(rule_id, "ERROR"),
                        message=(
                            f"Age group '{age_group}' is not a valid official age bracket "
                            f"({sorted(allowed_age_groups)})."
                        ),
                        suggestion="Assign a valid official age group bracket.",
                    )
                )
            elif edu_level and edu_level in levels_cfg:
                expected_age = levels_cfg[edu_level].get("official_age_group")
                if expected_age and age_group != expected_age:
                    rule_id = "INVALID_AGE_GROUP"
                    found.append(
                        Anomaly(
                            source_file=source_file,
                            sheet_name=sheet_name,
                            excel_row=excel_row,
                            institution_id=inst_id,
                            variable="age_group",
                            observed_value=age_group,
                            rule_id=rule_id,
                            severity=self.config.get_severity(rule_id, "ERROR"),
                            message=(
                                f"Age group '{age_group}' does not match official age bracket "
                                f"'{expected_age}' for level '{edu_level}'."
                            ),
                            suggestion=f"Update age_group to '{expected_age}' or verify education_level.",
                        )
                    )

        return found

    def _check_row_outliers(
        self,
        row: pd.Series,
        excel_row: int,
        source_file: str,
        sheet_name: str,
        inst_id: str | None,
    ) -> list[Anomaly]:
        if not self.config.is_rule_enabled("outlier_detection", True):
            return []

        found: list[Anomaly] = []
        thresholds = self.config.thresholds

        total = (
            float(row["total_enrollment"])
            if "total_enrollment" in row.index and pd.notna(row["total_enrollment"])
            else None
        )
        teachers = (
            float(row["teachers_total"])
            if "teachers_total" in row.index and pd.notna(row["teachers_total"])
            else None
        )
        classrooms = (
            float(row["classrooms_total"])
            if "classrooms_total" in row.index and pd.notna(row["classrooms_total"])
            else None
        )
        school_pop = (
            float(row["school_age_population"])
            if "school_age_population" in row.index and pd.notna(row["school_age_population"])
            else None
        )

        max_enroll = float(thresholds.get("max_enrollment_warning", 5000))
        if total is not None and total > max_enroll:
            rule_id = "EXTREME_ENROLLMENT"
            found.append(
                Anomaly(
                    source_file=source_file,
                    sheet_name=sheet_name,
                    excel_row=excel_row,
                    institution_id=inst_id,
                    variable="total_enrollment",
                    observed_value=int(total),
                    rule_id=rule_id,
                    severity=self.config.get_severity(rule_id, "WARNING"),
                    message=(
                        f"Exceptionally high total enrollment ({int(total)}) exceeds warning threshold "
                        f"({int(max_enroll)}). Retained for analyst review."
                    ),
                    suggestion="Confirm that the figure represents a single institution rather than a district aggregate.",
                )
            )

        max_teachers = float(thresholds.get("max_teachers_warning", 250))
        extreme_teachers_flagged = False
        if teachers is not None and teachers > max_teachers:
            extreme_teachers_flagged = True
            rule_id = "EXTREME_TEACHERS_COUNT"
            found.append(
                Anomaly(
                    source_file=source_file,
                    sheet_name=sheet_name,
                    excel_row=excel_row,
                    institution_id=inst_id,
                    variable="teachers_total",
                    observed_value=int(teachers),
                    rule_id=rule_id,
                    severity=self.config.get_severity(rule_id, "WARNING"),
                    message=(
                        f"Unusually high teacher count ({int(teachers)}) exceeds threshold ({int(max_teachers)})."
                    ),
                    suggestion="Check whether non-teaching staff or district totals were included.",
                )
            )

        if total is not None and total > 0 and teachers is not None and teachers > 0 and not extreme_teachers_flagged:
            st_ratio = total / teachers
            max_str = float(thresholds.get("max_student_teacher_ratio_warning", 75.0))
            min_str = float(thresholds.get("min_student_teacher_ratio_warning", 5.0))
            if st_ratio > max_str or st_ratio < min_str:
                rule_id = "EXTREME_STUDENT_TEACHER_RATIO"
                found.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=excel_row,
                        institution_id=inst_id,
                        variable="teachers_total",
                        observed_value=round(st_ratio, 2),
                        rule_id=rule_id,
                        severity=self.config.get_severity(rule_id, "WARNING"),
                        message=(
                            f"Unusual student-teacher ratio ({st_ratio:.2f}) outside normal range "
                            f"[{min_str:.1f}, {max_str:.1f}]."
                        ),
                        suggestion="Verify student enrollment and active teaching staff counts.",
                    )
                )

        if total is not None and total > 0 and classrooms is not None and classrooms > 0:
            spc = total / classrooms
            max_spc = float(thresholds.get("max_students_per_classroom_warning", 90.0))
            if spc > max_spc:
                rule_id = "EXTREME_CLASSROOM_DENSITY"
                found.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=excel_row,
                        institution_id=inst_id,
                        variable="classrooms_total",
                        observed_value=round(spc, 2),
                        rule_id=rule_id,
                        severity=self.config.get_severity(rule_id, "WARNING"),
                        message=(
                            f"Unusually high students-per-classroom ratio ({spc:.2f} > {max_spc:.1f})."
                        ),
                        suggestion="Verify whether multi-shift classrooms or incomplete building counts explain this ratio.",
                    )
                )

        if total is not None and total >= 0 and school_pop is not None and school_pop > 0:
            ger = (total / school_pop) * 100.0
            max_ger = float(thresholds.get("max_ger_warning", 150.0))
            min_ger = float(thresholds.get("min_ger_warning", 15.0))
            # Note: GER > 100% up to 150% is normal due to over-age/under-age repeaters and NOT flagged
            if ger > max_ger or ger < min_ger:
                rule_id = "SUSPICIOUS_GROSS_ENROLLMENT_RATE"
                found.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=excel_row,
                        institution_id=inst_id,
                        variable="school_age_population",
                        observed_value=round(ger, 2),
                        rule_id=rule_id,
                        severity=self.config.get_severity(rule_id, "WARNING"),
                        message=(
                            f"Suspicious Gross Enrollment Rate ({ger:.2f}%) outside plausibility interval "
                            f"[{min_ger:.1f}%, {max_ger:.1f}%]."
                        ),
                        suggestion="Verify catchment area school-age population denominator.",
                    )
                )

        return found

    def _check_yoy_variation(self, df: pd.DataFrame) -> list[Anomaly]:
        """Detect abnormal year-over-year enrollment swings (> 50%) for the same institution & level."""
        required_cols = {"country_code", "institution_id", "education_level", "year", "total_enrollment"}
        if not required_cols.issubset(df.columns):
            return []

        anomalies: list[Anomaly] = []
        max_yoy_pct = float(self.config.thresholds.get("max_yoy_change_pct_warning", 50.0))
        min_yr = int(self.config.thresholds.get("min_year", 2015))
        max_yr = int(self.config.thresholds.get("max_year", 2026))

        valid_mask = (
            df["country_code"].notna()
            & df["institution_id"].notna()
            & df["education_level"].notna()
            & df["year"].notna()
            & df["total_enrollment"].notna()
        )
        sub = df[valid_mask].copy()
        if sub.empty:
            return []

        sub = sub[(sub["year"] >= min_yr) & (sub["year"] <= max_yr) & (sub["total_enrollment"] > 0)]
        # Deduplicate logical keys before YoY check to avoid comparing duplicate rows
        sub = sub.drop_duplicates(subset=["country_code", "institution_id", "education_level", "year"], keep="first")
        sub = sub.sort_values(["country_code", "institution_id", "education_level", "year"])

        for (_, inst_id, _), group in sub.groupby(["country_code", "institution_id", "education_level"]):
            if len(group) < 2:
                continue
            prev_row = None
            for _, curr_row in group.iterrows():
                if prev_row is not None:
                    yr_diff = int(curr_row["year"]) - int(prev_row["year"])
                    prev_total = float(prev_row["total_enrollment"])
                    curr_total = float(curr_row["total_enrollment"])
                    if yr_diff == 1 and prev_total > 0:
                        pct_change = ((curr_total - prev_total) / prev_total) * 100.0
                        if abs(pct_change) > max_yoy_pct:
                            excel_row = int(curr_row.get("source_excel_row", 0))
                            source_file = str(curr_row.get("source_file", "unknown"))
                            sheet_name = str(curr_row.get("sheet_name", "education_data"))
                            rule_id = "ABNORMAL_YOY_VARIATION"
                            anomalies.append(
                                Anomaly(
                                    source_file=source_file,
                                    sheet_name=sheet_name,
                                    excel_row=excel_row,
                                    institution_id=str(inst_id),
                                    variable="total_enrollment",
                                    observed_value=round(pct_change, 2),
                                    rule_id=rule_id,
                                    severity=self.config.get_severity(rule_id, "WARNING"),
                                    message=(
                                        f"Abnormal year-over-year enrollment change ({pct_change:+.1f}%) between "
                                        f"{int(prev_row['year'])} ({int(prev_total)}) and "
                                        f"{int(curr_row['year'])} ({int(curr_total)})."
                                    ),
                                    suggestion="Confirm whether school merger, expansion, or data entry error occurred.",
                                )
                            )
                prev_row = curr_row

        return anomalies
