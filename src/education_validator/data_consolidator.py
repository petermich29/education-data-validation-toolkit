"""
Multi-source data consolidation, record routing (Validated vs. Rejected), and country-level statistics.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import pandas as pd

from .config import Anomaly, ValidationConfig


@dataclass
class ConsolidationResult:
    """Holds consolidated validated data, rejected records, and country-level statistics."""

    all_records_df: pd.DataFrame
    validated_df: pd.DataFrame
    rejected_df: pd.DataFrame
    country_statistics_df: pd.DataFrame
    total_records: int
    valid_records_count: int
    clean_records_count: int
    records_with_errors_count: int
    records_with_warnings_only_count: int


class DataConsolidator:
    """
    Merges normalized and indicator-enriched DataFrames from multiple files,
    separating valid records from those with blocking ERROR anomalies while
    preserving full row provenance.
    """

    INTEGER_DISPLAY_COLUMNS = [
        "year",
        "total_enrollment",
        "male_enrollment",
        "female_enrollment",
        "teachers_total",
        "classrooms_total",
        "age_appropriate_enrollment",
        "school_age_population",
        "source_excel_row",
    ]

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()

    def consolidate(
        self,
        dataframes: list[pd.DataFrame],
        anomalies: list[Anomaly],
    ) -> ConsolidationResult:
        """
        Consolidate a list of processed DataFrames and partition rows into
        `validated_df` (no blocking ERRORs) and `rejected_df` (>= 1 blocking ERROR).
        """
        if not dataframes:
            empty = pd.DataFrame()
            return ConsolidationResult(
                all_records_df=empty,
                validated_df=empty,
                rejected_df=empty,
                country_statistics_df=empty,
                total_records=0,
                valid_records_count=0,
                clean_records_count=0,
                records_with_errors_count=0,
                records_with_warnings_only_count=0,
            )

        combined = pd.concat(dataframes, ignore_index=True)

        # Index row-level anomalies by (source_file, sheet_name, excel_row)
        row_errors: dict[tuple[str, str, int], list[Anomaly]] = defaultdict(list)
        row_warnings: dict[tuple[str, str, int], list[Anomaly]] = defaultdict(list)

        for anom in anomalies:
            if anom.excel_row is None:
                continue
            key = (anom.source_file, anom.sheet_name, int(anom.excel_row))
            if anom.severity == "ERROR":
                row_errors[key].append(anom)
            elif anom.severity == "WARNING":
                row_warnings[key].append(anom)

        is_rejected_mask: list[bool] = []
        has_warning_mask: list[bool] = []
        status_list: list[str] = []
        error_count_list: list[int] = []
        warning_count_list: list[int] = []
        error_rules_list: list[str] = []
        warning_rules_list: list[str] = []
        rejection_reasons_list: list[str] = []

        for _, row in combined.iterrows():
            s_file = str(row.get("source_file", "unknown"))
            s_sheet = str(row.get("sheet_name", "education_data"))
            e_row = int(row.get("source_excel_row", 0))
            key = (s_file, s_sheet, e_row)

            errs = row_errors.get(key, [])
            warns = row_warnings.get(key, [])

            err_rules = sorted({a.rule_id for a in errs})
            warn_rules = sorted({a.rule_id for a in warns})

            error_count_list.append(len(errs))
            warning_count_list.append(len(warns))
            error_rules_list.append(", ".join(err_rules))
            warning_rules_list.append(", ".join(warn_rules))
            rejection_reasons_list.append(" | ".join(a.message for a in errs))

            if errs:
                is_rejected_mask.append(True)
                has_warning_mask.append(bool(warns))
                status_list.append("REJECTED")
            elif warns:
                is_rejected_mask.append(False)
                has_warning_mask.append(True)
                status_list.append("VALID_WITH_WARNINGS")
            else:
                is_rejected_mask.append(False)
                has_warning_mask.append(False)
                status_list.append("VALID")

        combined["validation_status"] = status_list
        combined["error_count"] = error_count_list
        combined["warning_count"] = warning_count_list
        combined["warning_rules"] = warning_rules_list
        combined["rejection_rules"] = error_rules_list
        combined["rejection_reasons"] = rejection_reasons_list

        # Convert integer-typed columns to pandas nullable Int64 so outputs display clean integers
        for int_col in self.INTEGER_DISPLAY_COLUMNS:
            if int_col in combined.columns:
                try:
                    combined[int_col] = pd.to_numeric(combined[int_col], errors="coerce").astype("Int64")
                except Exception:
                    pass

        rej_series = pd.Series(is_rejected_mask, index=combined.index)
        warn_series = pd.Series(has_warning_mask, index=combined.index)

        validated_cols = [
            c for c in combined.columns if c not in {"error_count", "rejection_rules", "rejection_reasons"}
        ]
        validated_df = combined[~rej_series][validated_cols].copy().reset_index(drop=True)
        rejected_df = combined[rej_series].copy().reset_index(drop=True)

        total_records = len(combined)
        records_with_errors_count = int(rej_series.sum())
        records_with_warnings_only_count = int((~rej_series & warn_series).sum())
        clean_records_count = int((~rej_series & ~warn_series).sum())
        valid_records_count = len(validated_df)

        country_stats_df = self._compute_country_statistics(combined, validated_df)

        return ConsolidationResult(
            all_records_df=combined,
            validated_df=validated_df,
            rejected_df=rejected_df,
            country_statistics_df=country_stats_df,
            total_records=total_records,
            valid_records_count=valid_records_count,
            clean_records_count=clean_records_count,
            records_with_errors_count=records_with_errors_count,
            records_with_warnings_only_count=records_with_warnings_only_count,
        )

    def _compute_country_statistics(
        self,
        all_df: pd.DataFrame,
        validated_df: pd.DataFrame,
    ) -> pd.DataFrame:
        """Build summary quality and enrollment statistics grouped by source file / country."""
        if all_df.empty:
            return pd.DataFrame()

        group_col = "source_file" if "source_file" in all_df.columns else "country_code"
        countries_cfg = self.config.classifications.get("countries", {})

        stats_rows = []
        for grp_val, group in all_df.groupby(group_col, dropna=False):
            valid_codes = [
                str(c)
                for c in group["country_code"].dropna().unique()
                if str(c) in countries_cfg
            ]
            c_code = valid_codes[0] if valid_codes else (
                str(group["country_code"].dropna().iloc[0])
                if not group["country_code"].dropna().empty
                else "UNKNOWN"
            )
            c_name = countries_cfg.get(c_code, {}).get(
                "country_name",
                str(group["country_name"].dropna().iloc[0])
                if "country_name" in group.columns and not group["country_name"].dropna().empty
                else "Unknown Country",
            )

            total_rec = len(group)
            rej_rec = int((group["validation_status"] == "REJECTED").sum())
            warn_rec = int((group["validation_status"] == "VALID_WITH_WARNINGS").sum())
            clean_rec = int((group["validation_status"] == "VALID").sum())
            accepted_rec = clean_rec + warn_rec
            acceptance_rate = round((accepted_rec / total_rec) * 100.0, 2) if total_rec > 0 else 0.0

            val_sub = validated_df[validated_df[group_col] == grp_val] if group_col in validated_df.columns else pd.DataFrame()

            total_students = int(val_sub["total_enrollment"].dropna().sum()) if not val_sub.empty and "total_enrollment" in val_sub.columns else 0
            male_students = int(val_sub["male_enrollment"].dropna().sum()) if not val_sub.empty and "male_enrollment" in val_sub.columns else 0
            female_students = int(val_sub["female_enrollment"].dropna().sum()) if not val_sub.empty and "female_enrollment" in val_sub.columns else 0
            total_teachers = int(val_sub["teachers_total"].dropna().sum()) if not val_sub.empty and "teachers_total" in val_sub.columns else 0

            avg_f_pct = (
                round(float(val_sub["female_enrollment_pct"].dropna().mean()), 2)
                if not val_sub.empty and "female_enrollment_pct" in val_sub.columns and not val_sub["female_enrollment_pct"].dropna().empty
                else None
            )
            avg_str = (
                round(float(val_sub["student_teacher_ratio"].dropna().mean()), 2)
                if not val_sub.empty and "student_teacher_ratio" in val_sub.columns and not val_sub["student_teacher_ratio"].dropna().empty
                else None
            )
            avg_ger = (
                round(float(val_sub["gross_enrollment_rate"].dropna().mean()), 2)
                if not val_sub.empty and "gross_enrollment_rate" in val_sub.columns and not val_sub["gross_enrollment_rate"].dropna().empty
                else None
            )

            stats_rows.append(
                {
                    "source_file": str(grp_val),
                    "country_code": c_code,
                    "country_name": c_name,
                    "total_records": total_rec,
                    "clean_records": clean_rec,
                    "records_with_warnings": warn_rec,
                    "accepted_records_total": accepted_rec,
                    "rejected_records_with_errors": rej_rec,
                    "acceptance_rate_pct": acceptance_rate,
                    "total_students_enrolled": total_students,
                    "male_students_enrolled": male_students,
                    "female_students_enrolled": female_students,
                    "total_teachers": total_teachers,
                    "avg_female_enrollment_pct": avg_f_pct,
                    "avg_student_teacher_ratio": avg_str,
                    "avg_gross_enrollment_rate_pct": avg_ger,
                }
            )

        return pd.DataFrame(stats_rows)
