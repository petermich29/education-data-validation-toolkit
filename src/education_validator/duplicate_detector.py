"""
Logical-key duplicate detection and institution metadata consistency verification.
"""

from __future__ import annotations

import pandas as pd

from .config import Anomaly, ValidationConfig


class DuplicateDetector:
    """
    Detects duplicates using the logical composite key:
    `country_code + year + institution_id + education_level`.

    Distinguishes:
    - Exact duplicates (`EXACT_DUPLICATE`)
    - Conflicting duplicates with differing metric values (`CONFLICTING_DUPLICATE`)
    - Institution metadata inconsistencies across years/levels (`INSTITUTION_METADATA_INCONSISTENCY`)
    """

    METRIC_COLUMNS = [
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

    def detect(self, df: pd.DataFrame) -> list[Anomaly]:
        """Run duplicate and institutional key consistency checks on `df`."""
        if not self.config.is_rule_enabled("duplicate_detection", True):
            return []

        anomalies: list[Anomaly] = []
        logical_key = [col for col in self.config.logical_key if col in df.columns]
        if len(logical_key) < len(self.config.logical_key):
            return anomalies

        # Filter rows where all logical key components are non-null
        valid_key_mask = df[logical_key].notna().all(axis=1)
        valid_df = df[valid_key_mask]

        metric_cols = [c for c in self.METRIC_COLUMNS if c in df.columns]

        seen_keys: dict[tuple, dict] = {}
        for _, row in valid_df.iterrows():
            key_tuple = tuple(
                int(row[col]) if col == "year" and pd.notna(row[col]) else str(row[col])
                for col in logical_key
            )
            excel_row = int(row.get("source_excel_row", 0))
            source_file = str(row.get("source_file", "unknown"))
            sheet_name = str(row.get("sheet_name", "education_data"))
            inst_id = str(row.get("institution_id")) if pd.notna(row.get("institution_id")) else None

            current_metrics = tuple(
                None if pd.isna(row[c]) else float(row[c]) for c in metric_cols
            )

            if key_tuple not in seen_keys:
                seen_keys[key_tuple] = {
                    "excel_row": excel_row,
                    "source_file": source_file,
                    "metrics": current_metrics,
                }
            else:
                first_info = seen_keys[key_tuple]
                first_row = first_info["excel_row"]
                key_label = " | ".join(f"{k}={v}" for k, v in zip(logical_key, key_tuple))

                if current_metrics == first_info["metrics"]:
                    rule_id = "EXACT_DUPLICATE"
                    anomalies.append(
                        Anomaly(
                            source_file=source_file,
                            sheet_name=sheet_name,
                            excel_row=excel_row,
                            institution_id=inst_id,
                            variable="+".join(logical_key),
                            observed_value=key_label,
                            rule_id=rule_id,
                            severity=self.config.get_severity(rule_id, "ERROR"),
                            message=(
                                f"Exact duplicate record for logical key ({key_label}), "
                                f"identical to row {first_row}."
                            ),
                            suggestion=f"Remove duplicate row {excel_row} (already recorded at row {first_row}).",
                        )
                    )
                else:
                    rule_id = "CONFLICTING_DUPLICATE"
                    anomalies.append(
                        Anomaly(
                            source_file=source_file,
                            sheet_name=sheet_name,
                            excel_row=excel_row,
                            institution_id=inst_id,
                            variable="+".join(logical_key),
                            observed_value=key_label,
                            rule_id=rule_id,
                            severity=self.config.get_severity(rule_id, "ERROR"),
                            message=(
                                f"Conflicting duplicate record for logical key ({key_label}): "
                                f"enrollment/resource figures differ from row {first_row}."
                            ),
                            suggestion=(
                                f"Reconcile conflicting figures between row {first_row} and row {excel_row} "
                                "with the reporting institution."
                            ),
                        )
                    )

        # Check metadata consistency when an institution_id is legitimately repeated across years/levels
        if {"country_code", "institution_id", "region"}.issubset(df.columns):
            inst_regions: dict[tuple[str, str], tuple[str, int]] = {}
            for _, row in df.iterrows():
                c_code = row.get("country_code")
                inst_id = row.get("institution_id")
                region = row.get("region")
                if pd.isna(c_code) or pd.isna(inst_id) or pd.isna(region):
                    continue
                inst_key = (str(c_code), str(inst_id))
                reg_str = str(region)
                excel_row = int(row.get("source_excel_row", 0))
                source_file = str(row.get("source_file", "unknown"))
                sheet_name = str(row.get("sheet_name", "education_data"))

                if inst_key not in inst_regions:
                    inst_regions[inst_key] = (reg_str, excel_row)
                else:
                    prev_region, prev_row = inst_regions[inst_key]
                    if reg_str != prev_region:
                        rule_id = "INSTITUTION_METADATA_INCONSISTENCY"
                        anomalies.append(
                            Anomaly(
                                source_file=source_file,
                                sheet_name=sheet_name,
                                excel_row=excel_row,
                                institution_id=str(inst_id),
                                variable="region",
                                observed_value=reg_str,
                                rule_id=rule_id,
                                severity=self.config.get_severity(rule_id, "WARNING"),
                                message=(
                                    f"Institution '{inst_id}' is reported in region '{reg_str}' at row {excel_row}, "
                                    f"but in region '{prev_region}' at row {prev_row}."
                                ),
                                suggestion="Verify the official administrative region for this institution.",
                            )
                        )

        return anomalies
