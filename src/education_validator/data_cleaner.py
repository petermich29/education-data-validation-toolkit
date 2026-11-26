"""
Data normalization and safe type conversion without destructive silent replacements.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

import numpy as np
import pandas as pd

from .config import Anomaly, ValidationConfig


@dataclass
class CleaningResult:
    """Holds the normalized DataFrame, conversion anomalies, and cell-level type failure tracker."""

    dataframe: pd.DataFrame
    anomalies: list[Anomaly] = field(default_factory=list)
    type_error_cells: set[tuple[int, str]] = field(default_factory=set)


class DataCleaner:
    """
    Normalizes column headers, string whitespace, category aliases, and numeric formats.
    Never replaces missing values with zero; records conversion errors explicitly.
    """

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()

    def clean(
        self,
        df: pd.DataFrame,
        column_mapping: dict[str, str] | None = None,
    ) -> CleaningResult:
        """Normalize a copy of `df` and capture any data-type conversion failures."""
        work = df.copy()
        anomalies: list[Anomaly] = []
        type_error_cells: set[tuple[int, str]] = set()

        # Ensure provenance columns exist even when called directly in unit tests
        if "source_file" not in work.columns:
            work["source_file"] = "in_memory"
        if "sheet_name" not in work.columns:
            work["sheet_name"] = self.config.expected_sheet
        if "source_excel_row" not in work.columns:
            work["source_excel_row"] = [int(i) + 2 for i in range(len(work))]

        # 1. Normalize column names
        if column_mapping:
            work = work.rename(columns=column_mapping)
        else:
            aliases = {k.strip().lower(): v for k, v in self.config.column_aliases.items()}
            rename_map: dict[str, str] = {}
            for col in work.columns:
                if col in {"source_file", "sheet_name", "source_excel_row"}:
                    continue
                norm = str(col).strip().lower()
                rename_map[col] = aliases.get(norm, norm)
            work = work.rename(columns=rename_map)

        # 2. Clean string columns: strip whitespace, turn empty strings into None/NaN
        col_types = self.config.column_types
        level_aliases = {
            k.strip().upper(): v
            for k, v in self.config.classifications.get("education_level_aliases", {}).items()
        }

        for col, expected_type in col_types.items():
            if col not in work.columns:
                continue

            if expected_type == "string":
                cleaned_vals: list[Any] = []
                for val in work[col].tolist():
                    if val is None or (isinstance(val, float) and np.isnan(val)) or pd.isna(val):
                        cleaned_vals.append(None)
                    else:
                        s_val = str(val).strip()
                        if s_val == "" or s_val.lower() in {"nan", "none", "null"}:
                            cleaned_vals.append(None)
                        else:
                            if col == "country_code":
                                s_val = s_val.upper()
                            elif col == "education_level":
                                upper_val = s_val.upper()
                                s_val = level_aliases.get(upper_val, upper_val)
                            cleaned_vals.append(s_val)
                work[col] = pd.Series(cleaned_vals, index=work.index, dtype=object)

        # 3. Clean and validate numeric columns (integer and float)
        for col, expected_type in col_types.items():
            if col not in work.columns or expected_type not in {"integer", "float"}:
                continue

            parsed_values: list[Any] = []
            for idx, row in work.iterrows():
                raw_val = row[col]
                excel_row = int(row["source_excel_row"])
                source_file = str(row["source_file"])
                sheet_name = str(row["sheet_name"])
                inst_id = row.get("institution_id") if pd.notna(row.get("institution_id")) else None

                if raw_val is None or (isinstance(raw_val, float) and np.isnan(raw_val)) or pd.isna(raw_val):
                    parsed_values.append(np.nan)
                    continue

                if isinstance(raw_val, str):
                    s_clean = raw_val.strip()
                    if s_clean == "" or s_clean.lower() in {"nan", "none", "null"}:
                        parsed_values.append(np.nan)
                        continue
                else:
                    s_clean = None

                success, num_val = self._try_parse_number(raw_val, expected_type=expected_type, is_year=(col == "year"))
                if success:
                    parsed_values.append(num_val)
                else:
                    parsed_values.append(np.nan)
                    type_error_cells.add((excel_row, col))
                    if self.config.is_rule_enabled("check_data_types", True):
                        rule_id = "INVALID_YEAR_FORMAT" if col == "year" else "INVALID_DATA_TYPE"
                        anomalies.append(
                            Anomaly(
                                source_file=source_file,
                                sheet_name=sheet_name,
                                excel_row=excel_row,
                                institution_id=str(inst_id) if inst_id is not None else None,
                                variable=col,
                                observed_value=raw_val,
                                rule_id=rule_id,
                                severity=self.config.get_severity(rule_id, "ERROR"),
                                message=(
                                    f"Invalid {expected_type} value '{raw_val}' in column '{col}' "
                                    f"(row {excel_row})."
                                ),
                                suggestion=f"Provide a valid {expected_type} value for '{col}'.",
                            )
                        )

            work[col] = pd.Series(parsed_values, index=work.index, dtype="float64")

        # 4. Order columns deterministically
        canonical_order = [
            c for c in (self.config.required_columns + self.config.optional_columns) if c in work.columns
        ]
        provenance_cols = [c for c in ["source_file", "sheet_name", "source_excel_row"] if c in work.columns]
        other_cols = [c for c in work.columns if c not in canonical_order and c not in provenance_cols]
        work = work[canonical_order + other_cols + provenance_cols]

        return CleaningResult(
            dataframe=work,
            anomalies=anomalies,
            type_error_cells=type_error_cells,
        )

    @staticmethod
    def _try_parse_number(
        value: Any,
        expected_type: str,
        is_year: bool = False,
    ) -> tuple[bool, float | int]:
        """
        Safely attempt to parse a numeric value.
        Supports strings with spaces or thousand commas (e.g. '1,200' or ' 620 '),
        and academic year strings like '2023/2024' or '2023-2024' (normalized to start year 2023).
        Rejects ambiguous strings like 'approx 420' or '202X'.
        """
        if isinstance(value, bool):
            return False, np.nan

        if isinstance(value, (int, np.integer)):
            return True, int(value)

        if isinstance(value, (float, np.floating)):
            if np.isnan(value):
                return False, np.nan
            if expected_type == "integer":
                if float(value).is_integer():
                    return True, int(round(float(value)))
                return False, np.nan
            return True, float(value)

        s = str(value).strip()
        if is_year:
            # Allow '2023-2024' or '2023/2024' -> 2023
            m = re.fullmatch(r"(\d{4})\s*[-/]\s*(\d{2,4})", s)
            if m:
                return True, int(m.group(1))

        # Remove spaces used as thousand separators (e.g. "1 200")
        s_no_spaces = re.sub(r"(?<=\d)\s+(?=\d{3}\b)", "", s)
        # Remove commas used as thousand separators (e.g. "1,200")
        s_normalized = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s_no_spaces)

        try:
            f_val = float(s_normalized)
        except ValueError:
            return False, np.nan

        if np.isnan(f_val) or np.isinf(f_val):
            return False, np.nan

        if expected_type == "integer":
            if f_val.is_integer():
                return True, int(round(f_val))
            return False, np.nan

        return True, float(f_val)
