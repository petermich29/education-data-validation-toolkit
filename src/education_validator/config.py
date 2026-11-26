"""
Configuration management and core data models for the Education Data Validation Toolkit.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any


DEFAULT_SCHEMA: dict[str, Any] = {
    "schema_version": "1.0.0",
    "expected_sheet": "education_data",
    "optional_sheets": ["indicator_data"],
    "logical_key": [
        "country_code",
        "year",
        "institution_id",
        "education_level",
    ],
    "required_columns": [
        "country_code",
        "country_name",
        "year",
        "institution_id",
        "institution_name",
        "region",
        "education_level",
        "total_enrollment",
        "male_enrollment",
        "female_enrollment",
        "teachers_total",
        "classrooms_total",
        "age_appropriate_enrollment",
        "school_age_population",
    ],
    "optional_columns": [
        "age_group",
        "declared_female_pct",
        "declared_student_teacher_ratio",
        "declared_ger",
    ],
    "critical_identifier_columns": [
        "country_code",
        "year",
        "institution_id",
        "education_level",
    ],
    "critical_metric_columns": [
        "total_enrollment",
        "male_enrollment",
        "female_enrollment",
    ],
    "optional_nullable_columns": [
        "country_name",
        "institution_name",
        "region",
        "teachers_total",
        "classrooms_total",
        "age_appropriate_enrollment",
        "school_age_population",
    ],
    "column_types": {
        "country_code": "string",
        "country_name": "string",
        "year": "integer",
        "institution_id": "string",
        "institution_name": "string",
        "region": "string",
        "education_level": "string",
        "age_group": "string",
        "total_enrollment": "integer",
        "male_enrollment": "integer",
        "female_enrollment": "integer",
        "teachers_total": "integer",
        "classrooms_total": "integer",
        "age_appropriate_enrollment": "integer",
        "school_age_population": "integer",
        "declared_female_pct": "float",
        "declared_student_teacher_ratio": "float",
        "declared_ger": "float",
    },
    "column_aliases": {
        "country": "country_code",
        "iso_code": "country_code",
        "pays_code": "country_code",
        "school_year": "year",
        "academic_year": "year",
        "annee": "year",
        "inst_id": "institution_id",
        "school_id": "institution_id",
        "etablissement_id": "institution_id",
        "school_name": "institution_name",
        "inst_name": "institution_name",
        "level": "education_level",
        "isced_level": "education_level",
        "total_students": "total_enrollment",
        "effectif_total": "total_enrollment",
        "boys_enrollment": "male_enrollment",
        "male_students": "male_enrollment",
        "girls_enrollment": "female_enrollment",
        "female_students": "female_enrollment",
        "teachers": "teachers_total",
        "classrooms": "classrooms_total",
        "official_age_enrollment": "age_appropriate_enrollment",
        "population_school_age": "school_age_population",
    },
    "validation_rules": {
        "check_missing_identifiers": True,
        "check_missing_metrics": True,
        "check_data_types": True,
        "non_negative_values": True,
        "enrollment_consistency": True,
        "age_enrollment_bounds": True,
        "teacher_classroom_coherence": True,
        "duplicate_detection": True,
        "category_validation": True,
        "age_group_validation": True,
        "outlier_detection": True,
        "yoy_variation_check": True,
        "indicator_verification": True,
    },
    "thresholds": {
        "min_year": 2015,
        "max_year": 2026,
        "max_enrollment_warning": 5000,
        "max_teachers_warning": 250,
        "min_student_teacher_ratio_warning": 5.0,
        "max_student_teacher_ratio_warning": 75.0,
        "max_students_per_classroom_warning": 90.0,
        "max_ger_warning": 150.0,
        "min_ger_warning": 15.0,
        "max_yoy_change_pct_warning": 50.0,
        "indicator_pct_tolerance": 1.0,
        "indicator_ratio_tolerance": 0.5,
    },
    "severity": {
        "MISSING_EXPECTED_SHEET": "ERROR",
        "MISSING_REQUIRED_COLUMN": "ERROR",
        "MISSPELLED_COLUMN_NAME": "WARNING",
        "UNEXPECTED_EXTRA_COLUMN": "INFO",
        "EMPTY_DATASET": "ERROR",
        "MISSING_IDENTIFIER": "ERROR",
        "MISSING_CRITICAL_VALUE": "ERROR",
        "MISSING_OPTIONAL_VALUE": "WARNING",
        "INVALID_DATA_TYPE": "ERROR",
        "INVALID_YEAR_FORMAT": "ERROR",
        "YEAR_OUT_OF_RANGE": "ERROR",
        "NEGATIVE_VALUE": "ERROR",
        "ENROLLMENT_CONSISTENCY": "ERROR",
        "AGE_ENROLLMENT_EXCEEDS_TOTAL": "ERROR",
        "ZERO_TEACHERS_WITH_ENROLLMENT": "WARNING",
        "ZERO_CLASSROOMS_WITH_ENROLLMENT": "WARNING",
        "EXACT_DUPLICATE": "ERROR",
        "CONFLICTING_DUPLICATE": "ERROR",
        "REPEATED_INSTITUTION_ID_CONTEXT": "INFO",
        "INSTITUTION_METADATA_INCONSISTENCY": "WARNING",
        "INVALID_EDUCATION_LEVEL": "ERROR",
        "INVALID_AGE_GROUP": "ERROR",
        "UNKNOWN_COUNTRY_CODE": "ERROR",
        "UNKNOWN_REGION_CATEGORY": "WARNING",
        "EXTREME_ENROLLMENT": "WARNING",
        "EXTREME_TEACHERS_COUNT": "WARNING",
        "EXTREME_STUDENT_TEACHER_RATIO": "WARNING",
        "EXTREME_CLASSROOM_DENSITY": "WARNING",
        "SUSPICIOUS_GROSS_ENROLLMENT_RATE": "WARNING",
        "ABNORMAL_YOY_VARIATION": "WARNING",
        "INDICATOR_ZERO_DENOMINATOR": "WARNING",
        "DECLARED_INDICATOR_MISMATCH": "WARNING",
    },
}

DEFAULT_CLASSIFICATIONS: dict[str, Any] = {
    "countries": {
        "CTA": {
            "country_name": "Republic of Aurelia",
            "regions": ["North", "South", "East", "West", "Central", "Capital District"],
        },
        "CTB": {
            "country_name": "Kingdom of Borealis",
            "regions": ["Highlands", "Lowlands", "Coastal", "Metropolitan", "Eastern Valley"],
        },
        "CTC": {
            "country_name": "Federation of Cyrenia",
            "regions": ["Maritime", "Savannah", "Central Plateau", "Delta", "Northern Frontier"],
        },
    },
    "education_levels": {
        "ISCED_1_PRIMARY": {
            "label": "Primary Education (ISCED 1)",
            "official_age_group": "6-11",
            "min_age": 6,
            "max_age": 11,
        },
        "ISCED_2_LOWER_SECONDARY": {
            "label": "Lower Secondary Education (ISCED 2)",
            "official_age_group": "12-14",
            "min_age": 12,
            "max_age": 14,
        },
        "ISCED_3_UPPER_SECONDARY": {
            "label": "Upper Secondary Education (ISCED 3)",
            "official_age_group": "15-17",
            "min_age": 15,
            "max_age": 17,
        },
    },
    "education_level_aliases": {
        "PRIMARY": "ISCED_1_PRIMARY",
        "ISCED 1": "ISCED_1_PRIMARY",
        "ISCED_1": "ISCED_1_PRIMARY",
        "PRIMAIRE": "ISCED_1_PRIMARY",
        "LOWER SECONDARY": "ISCED_2_LOWER_SECONDARY",
        "LOWER_SECONDARY": "ISCED_2_LOWER_SECONDARY",
        "ISCED 2": "ISCED_2_LOWER_SECONDARY",
        "ISCED_2": "ISCED_2_LOWER_SECONDARY",
        "UPPER SECONDARY": "ISCED_3_UPPER_SECONDARY",
        "UPPER_SECONDARY": "ISCED_3_UPPER_SECONDARY",
        "ISCED 3": "ISCED_3_UPPER_SECONDARY",
        "ISCED_3": "ISCED_3_UPPER_SECONDARY",
    },
    "allowed_age_groups": ["6-11", "12-14", "15-17"],
}


@dataclass
class Anomaly:
    """Represents a single data quality anomaly, error, or warning."""

    source_file: str
    sheet_name: str
    excel_row: int | None
    institution_id: str | None
    variable: str
    observed_value: Any
    rule_id: str
    severity: str
    message: str
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert the anomaly into a serializable dictionary."""
        data = asdict(self)
        # Ensure observed_value is JSON/Excel friendly
        val = data["observed_value"]
        if val is not None and not isinstance(val, (str, int, float, bool)):
            data["observed_value"] = str(val)
        return data


class ValidationConfig:
    """Holds schema definitions, thresholds, severities, and reference classifications."""

    def __init__(
        self,
        schema: dict[str, Any] | None = None,
        classifications: dict[str, Any] | None = None,
    ) -> None:
        self.schema: dict[str, Any] = json.loads(json.dumps(DEFAULT_SCHEMA))
        if schema:
            self._deep_update(self.schema, schema)

        self.classifications: dict[str, Any] = json.loads(json.dumps(DEFAULT_CLASSIFICATIONS))
        if classifications:
            self._deep_update(self.classifications, classifications)

    @staticmethod
    def _deep_update(base: dict[str, Any], overrides: dict[str, Any]) -> None:
        for k, v in overrides.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                ValidationConfig._deep_update(base[k], v)
            else:
                base[k] = v

    @classmethod
    def from_files(
        cls,
        schema_path: Path | str | None = None,
        classifications_path: Path | str | None = None,
    ) -> "ValidationConfig":
        """Load configuration from JSON files, falling back to defaults if not provided."""
        schema_data: dict[str, Any] | None = None
        class_data: dict[str, Any] | None = None

        if schema_path:
            s_path = Path(schema_path)
            if s_path.exists():
                with s_path.open("r", encoding="utf-8") as f:
                    schema_data = json.load(f)
            else:
                raise FileNotFoundError(f"Schema configuration file not found: {s_path}")

            # Automatically check for classifications.json in the same directory if not explicitly specified
            if classifications_path is None:
                sibling_class = s_path.parent / "classifications.json"
                if sibling_class.exists():
                    classifications_path = sibling_class

        if classifications_path:
            c_path = Path(classifications_path)
            if c_path.exists():
                with c_path.open("r", encoding="utf-8") as f:
                    class_data = json.load(f)

        return cls(schema=schema_data, classifications=class_data)

    @property
    def expected_sheet(self) -> str:
        return str(self.schema.get("expected_sheet", "education_data"))

    @property
    def logical_key(self) -> list[str]:
        return list(self.schema.get("logical_key", ["country_code", "year", "institution_id", "education_level"]))

    @property
    def required_columns(self) -> list[str]:
        return list(self.schema.get("required_columns", []))

    @property
    def optional_columns(self) -> list[str]:
        return list(self.schema.get("optional_columns", []))

    @property
    def critical_identifier_columns(self) -> list[str]:
        return list(self.schema.get("critical_identifier_columns", []))

    @property
    def critical_metric_columns(self) -> list[str]:
        return list(self.schema.get("critical_metric_columns", []))

    @property
    def optional_nullable_columns(self) -> list[str]:
        return list(self.schema.get("optional_nullable_columns", []))

    @property
    def column_types(self) -> dict[str, str]:
        return dict(self.schema.get("column_types", {}))

    @property
    def column_aliases(self) -> dict[str, str]:
        return dict(self.schema.get("column_aliases", {}))

    @property
    def thresholds(self) -> dict[str, float | int]:
        return dict(self.schema.get("thresholds", {}))

    def is_rule_enabled(self, rule_key: str, default: bool = True) -> bool:
        return bool(self.schema.get("validation_rules", {}).get(rule_key, default))

    def get_severity(self, rule_id: str, default: str = "ERROR") -> str:
        return str(self.schema.get("severity", {}).get(rule_id, default))
