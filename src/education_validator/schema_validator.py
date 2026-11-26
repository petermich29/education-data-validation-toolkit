"""
Structural and schema validation for educational data tables.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import difflib
import pandas as pd

from .config import Anomaly, ValidationConfig

PROVENANCE_COLUMNS = {"source_file", "sheet_name", "source_excel_row"}


@dataclass
class SchemaValidationResult:
    """Outcome of validating a DataFrame's structure against the reference schema."""

    is_valid: bool
    anomalies: list[Anomaly] = field(default_factory=list)
    column_mapping: dict[str, str] = field(default_factory=dict)
    missing_required_columns: list[str] = field(default_factory=list)
    extra_columns: list[str] = field(default_factory=list)


class SchemaValidator:
    """Validates column presence, aliases, fuzzy misspellings, and dataset non-emptiness."""

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()

    def validate(
        self,
        df: pd.DataFrame | None,
        source_file: str = "unknown",
        sheet_name: str = "education_data",
    ) -> SchemaValidationResult:
        """
        Validate the structure of `df`.
        Distinguishes blocking structural errors (missing required columns, empty dataset)
        from non-blocking warnings (alias/misspelled column auto-mapped, unexpected extra columns).
        """
        anomalies: list[Anomaly] = []

        if df is None:
            return SchemaValidationResult(is_valid=False, anomalies=anomalies)

        raw_columns = [col for col in df.columns if col not in PROVENANCE_COLUMNS]
        if len(raw_columns) == 0 or len(df) == 0:
            anomalies.append(
                Anomaly(
                    source_file=source_file,
                    sheet_name=sheet_name,
                    excel_row=1,
                    institution_id=None,
                    variable="DATASET",
                    observed_value=f"{len(df)} rows, {len(raw_columns)} columns",
                    rule_id="EMPTY_DATASET",
                    severity=self.config.get_severity("EMPTY_DATASET", "ERROR"),
                    message=f"Dataset in '{source_file}' ({sheet_name}) is empty.",
                    suggestion="Provide at least one data record under the header row.",
                )
            )
            return SchemaValidationResult(is_valid=False, anomalies=anomalies)

        required_set = set(self.config.required_columns)
        optional_set = set(self.config.optional_columns)
        known_canonical = required_set | optional_set
        aliases = {k.strip().lower(): v for k, v in self.config.column_aliases.items()}

        column_mapping: dict[str, str] = {}
        mapped_targets: set[str] = set()

        # First pass: exact canonical matches (case/whitespace normalized)
        unmatched_raw: list[str] = []
        for raw_col in raw_columns:
            norm = str(raw_col).strip().lower()
            if norm in known_canonical:
                column_mapping[str(raw_col)] = norm
                mapped_targets.add(norm)
            else:
                unmatched_raw.append(str(raw_col))

        # Second pass: configured aliases and high-confidence fuzzy matches for misspelled headers
        still_unmatched: list[str] = []
        for raw_col in unmatched_raw:
            norm = raw_col.strip().lower()
            if norm in aliases and aliases[norm] not in mapped_targets:
                target = aliases[norm]
                column_mapping[raw_col] = target
                mapped_targets.add(target)
                anomalies.append(
                    Anomaly(
                        source_file=source_file,
                        sheet_name=sheet_name,
                        excel_row=1,
                        institution_id=None,
                        variable=raw_col,
                        observed_value=raw_col,
                        rule_id="MISSPELLED_COLUMN_NAME",
                        severity=self.config.get_severity("MISSPELLED_COLUMN_NAME", "WARNING"),
                        message=f"Non-standard column header '{raw_col}' mapped to canonical column '{target}'.",
                        suggestion=f"Rename column '{raw_col}' to '{target}' in the template.",
                    )
                )
            else:
                remaining_candidates = list(known_canonical - mapped_targets)
                close = difflib.get_close_matches(norm, remaining_candidates, n=1, cutoff=0.82)
                if close:
                    target = close[0]
                    column_mapping[raw_col] = target
                    mapped_targets.add(target)
                    anomalies.append(
                        Anomaly(
                            source_file=source_file,
                            sheet_name=sheet_name,
                            excel_row=1,
                            institution_id=None,
                            variable=raw_col,
                            observed_value=raw_col,
                            rule_id="MISSPELLED_COLUMN_NAME",
                            severity=self.config.get_severity("MISSPELLED_COLUMN_NAME", "WARNING"),
                            message=f"Misspelled column header '{raw_col}' auto-matched to '{target}'.",
                            suggestion=f"Correct header spelling from '{raw_col}' to '{target}'.",
                        )
                    )
                else:
                    still_unmatched.append(raw_col)

        # Third pass: check for missing required columns
        missing_required = [col for col in self.config.required_columns if col not in mapped_targets]
        for missing_col in missing_required:
            anomalies.append(
                Anomaly(
                    source_file=source_file,
                    sheet_name=sheet_name,
                    excel_row=1,
                    institution_id=None,
                    variable=missing_col,
                    observed_value="MISSING",
                    rule_id="MISSING_REQUIRED_COLUMN",
                    severity=self.config.get_severity("MISSING_REQUIRED_COLUMN", "ERROR"),
                    message=f"Required column '{missing_col}' is missing from '{source_file}' ({sheet_name}).",
                    suggestion=f"Add required column '{missing_col}' to sheet '{sheet_name}'.",
                )
            )

        # Fourth pass: report unexpected extra columns
        for extra_col in still_unmatched:
            anomalies.append(
                Anomaly(
                    source_file=source_file,
                    sheet_name=sheet_name,
                    excel_row=1,
                    institution_id=None,
                    variable=extra_col,
                    observed_value=extra_col,
                    rule_id="UNEXPECTED_EXTRA_COLUMN",
                    severity=self.config.get_severity("UNEXPECTED_EXTRA_COLUMN", "INFO"),
                    message=f"Unexpected extra column '{extra_col}' found in '{source_file}'.",
                    suggestion="Verify whether this column is needed or remove it from the reporting template.",
                )
            )

        is_valid = len(missing_required) == 0
        return SchemaValidationResult(
            is_valid=is_valid,
            anomalies=anomalies,
            column_mapping=column_mapping,
            missing_required_columns=missing_required,
            extra_columns=still_unmatched,
        )
