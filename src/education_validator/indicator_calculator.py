"""
Calculation and verification of educational statistical indicators.

Indicators computed:
1. Female enrollment proportion (%):
   P_f = (female_enrollment / total_enrollment) * 100
2. Student-teacher ratio:
   R_et = total_enrollment / teachers_total
3. Gross Enrollment Rate (GER / TBS, %):
   GER = (total_enrollment / school_age_population) * 100
   (Note: GER may legitimately exceed 100% due to over-age or under-age students.)
4. Age-appropriate enrollment share (%):
   P_age = (age_appropriate_enrollment / total_enrollment) * 100
5. Students per classroom:
   R_sc = total_enrollment / classrooms_total
"""

from __future__ import annotations

from dataclasses import dataclass, field
import numpy as np
import pandas as pd

from .config import Anomaly, ValidationConfig


@dataclass
class IndicatorResult:
    """Contains the DataFrame enriched with calculated indicators and any indicator anomalies."""

    dataframe: pd.DataFrame
    anomalies: list[Anomaly] = field(default_factory=list)


class IndicatorCalculator:
    """Calculates educational indicators safely and verifies them against declared values."""

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()

    def calculate_and_verify(
        self,
        df: pd.DataFrame,
        emit_zero_denominator_warnings: bool = True,
    ) -> IndicatorResult:
        """
        Compute indicators on a copy of `df` where denominators are valid (> 0),
        flag zero denominators, and compare recalculated indicators against declared values.
        """
        work = df.copy()
        anomalies: list[Anomaly] = []

        pct_tol = float(self.config.thresholds.get("indicator_pct_tolerance", 1.0))
        ratio_tol = float(self.config.thresholds.get("indicator_ratio_tolerance", 0.5))
        verify_enabled = self.config.is_rule_enabled("indicator_verification", True)

        female_pct_list: list[float] = []
        str_list: list[float] = []
        ger_list: list[float] = []
        age_share_list: list[float] = []
        classroom_density_list: list[float] = []

        for idx, row in work.iterrows():
            excel_row = (
                int(row["source_excel_row"])
                if "source_excel_row" in work.columns and pd.notna(row.get("source_excel_row"))
                else int(idx) + 2
            )
            source_file = str(row.get("source_file", "unknown"))
            sheet_name = str(row.get("sheet_name", "education_data"))
            inst_id = str(row["institution_id"]) if pd.notna(row.get("institution_id")) else None

            total = self._to_float(row.get("total_enrollment"))
            female = self._to_float(row.get("female_enrollment"))
            teachers = self._to_float(row.get("teachers_total"))
            classrooms = self._to_float(row.get("classrooms_total"))
            age_app = self._to_float(row.get("age_appropriate_enrollment"))
            school_pop = self._to_float(row.get("school_age_population"))

            # 1. Female Enrollment Percentage: P_f = (N_f / N_total) * 100
            female_pct = np.nan
            if total is not None and female is not None:
                if total == 0:
                    if emit_zero_denominator_warnings:
                        anomalies.append(
                            self._zero_denom_anomaly(
                                source_file,
                                sheet_name,
                                excel_row,
                                inst_id,
                                "total_enrollment",
                                "female_enrollment_pct",
                            )
                        )
                elif total > 0 and female >= 0:
                    female_pct = round((female / total) * 100.0, 2)
            female_pct_list.append(female_pct)

            # 2. Student-Teacher Ratio: R_et = N_total / N_teachers
            st_ratio = np.nan
            if total is not None and teachers is not None:
                if teachers == 0:
                    if emit_zero_denominator_warnings:
                        anomalies.append(
                            self._zero_denom_anomaly(
                                source_file,
                                sheet_name,
                                excel_row,
                                inst_id,
                                "teachers_total",
                                "student_teacher_ratio",
                            )
                        )
                elif teachers > 0 and total >= 0:
                    st_ratio = round(total / teachers, 2)
            str_list.append(st_ratio)

            # 3. Gross Enrollment Rate (GER / TBS): (total_enrollment / school_age_population) * 100
            ger = np.nan
            if total is not None and school_pop is not None:
                if school_pop == 0:
                    if emit_zero_denominator_warnings:
                        anomalies.append(
                            self._zero_denom_anomaly(
                                source_file,
                                sheet_name,
                                excel_row,
                                inst_id,
                                "school_age_population",
                                "gross_enrollment_rate",
                            )
                        )
                elif school_pop > 0 and total >= 0:
                    ger = round((total / school_pop) * 100.0, 2)
            ger_list.append(ger)

            # 4. Age-appropriate enrollment share (%)
            age_share = np.nan
            if total is not None and total > 0 and age_app is not None and 0 <= age_app <= total:
                age_share = round((age_app / total) * 100.0, 2)
            age_share_list.append(age_share)

            # 5. Students per classroom
            spc = np.nan
            if total is not None and total >= 0 and classrooms is not None and classrooms > 0:
                spc = round(total / classrooms, 2)
            classroom_density_list.append(spc)

            # 6. Compare declared vs recalculated indicators when present
            if verify_enabled:
                declared_f_pct = self._to_float(row.get("declared_female_pct"))
                if declared_f_pct is not None and not np.isnan(female_pct):
                    diff = abs(declared_f_pct - female_pct)
                    if diff > pct_tol:
                        anomalies.append(
                            self._mismatch_anomaly(
                                source_file=source_file,
                                sheet_name=sheet_name,
                                excel_row=excel_row,
                                inst_id=inst_id,
                                variable="declared_female_pct",
                                declared=declared_f_pct,
                                recalculated=female_pct,
                                diff=diff,
                                unit="percentage points",
                                label="female enrollment percentage",
                            )
                        )

                declared_str = self._to_float(row.get("declared_student_teacher_ratio"))
                if declared_str is not None and not np.isnan(st_ratio):
                    diff = abs(declared_str - st_ratio)
                    if diff > ratio_tol:
                        anomalies.append(
                            self._mismatch_anomaly(
                                source_file=source_file,
                                sheet_name=sheet_name,
                                excel_row=excel_row,
                                inst_id=inst_id,
                                variable="declared_student_teacher_ratio",
                                declared=declared_str,
                                recalculated=st_ratio,
                                diff=diff,
                                unit="ratio units",
                                label="student-teacher ratio",
                            )
                        )

                declared_ger = self._to_float(row.get("declared_ger"))
                if declared_ger is not None and not np.isnan(ger):
                    diff = abs(declared_ger - ger)
                    if diff > pct_tol:
                        anomalies.append(
                            self._mismatch_anomaly(
                                source_file=source_file,
                                sheet_name=sheet_name,
                                excel_row=excel_row,
                                inst_id=inst_id,
                                variable="declared_ger",
                                declared=declared_ger,
                                recalculated=ger,
                                diff=diff,
                                unit="percentage points",
                                label="Gross Enrollment Rate (GER)",
                            )
                        )

        work["female_enrollment_pct"] = pd.Series(female_pct_list, index=work.index, dtype="float64")
        work["student_teacher_ratio"] = pd.Series(str_list, index=work.index, dtype="float64")
        work["gross_enrollment_rate"] = pd.Series(ger_list, index=work.index, dtype="float64")
        work["age_appropriate_share_pct"] = pd.Series(age_share_list, index=work.index, dtype="float64")
        work["students_per_classroom"] = pd.Series(classroom_density_list, index=work.index, dtype="float64")

        return IndicatorResult(dataframe=work, anomalies=anomalies)

    @staticmethod
    def _to_float(val: object) -> float | None:
        if val is None or pd.isna(val):
            return None
        try:
            f_val = float(val)
            return None if np.isnan(f_val) else f_val
        except (TypeError, ValueError):
            return None

    def _zero_denom_anomaly(
        self,
        source_file: str,
        sheet_name: str,
        excel_row: int,
        inst_id: str | None,
        denom_col: str,
        indicator_name: str,
    ) -> Anomaly:
        rule_id = "INDICATOR_ZERO_DENOMINATOR"
        return Anomaly(
            source_file=source_file,
            sheet_name=sheet_name,
            excel_row=excel_row,
            institution_id=inst_id,
            variable=denom_col,
            observed_value=0,
            rule_id=rule_id,
            severity=self.config.get_severity(rule_id, "WARNING"),
            message=(
                f"Cannot compute '{indicator_name}' at row {excel_row} because denominator "
                f"'{denom_col}' is zero."
            ),
            suggestion=f"Verify '{denom_col}' to enable calculation of '{indicator_name}'.",
        )

    def _mismatch_anomaly(
        self,
        source_file: str,
        sheet_name: str,
        excel_row: int,
        inst_id: str | None,
        variable: str,
        declared: float,
        recalculated: float,
        diff: float,
        unit: str,
        label: str,
    ) -> Anomaly:
        rule_id = "DECLARED_INDICATOR_MISMATCH"
        return Anomaly(
            source_file=source_file,
            sheet_name=sheet_name,
            excel_row=excel_row,
            institution_id=inst_id,
            variable=variable,
            observed_value=declared,
            rule_id=rule_id,
            severity=self.config.get_severity(rule_id, "WARNING"),
            message=(
                f"Declared {label} ({declared:.2f}) differs from recalculated value "
                f"({recalculated:.2f}) by {diff:.2f} {unit}."
            ),
            suggestion="Adopt the recalculated indicator or verify the underlying numerator/denominator counts.",
        )
