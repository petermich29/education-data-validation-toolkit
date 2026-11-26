"""
Education Data Validation & Consolidation Toolkit.

A modular Python package for automating quality control, structural validation,
statistical consistency verification, indicator calculation, and multi-source
consolidation of educational statistical datasets.
"""

from .config import Anomaly, ValidationConfig
from .data_cleaner import DataCleaner
from .data_consolidator import DataConsolidator
from .duplicate_detector import DuplicateDetector
from .excel_reader import ExcelReader
from .indicator_calculator import IndicatorCalculator
from .pipeline import ValidationPipeline
from .report_generator import ReportGenerator
from .schema_validator import SchemaValidator
from .validation_rules import ValidationRuleEngine, validate_enrollment_consistency

__version__ = "1.0.0"

__all__ = [
    "Anomaly",
    "ValidationConfig",
    "ExcelReader",
    "SchemaValidator",
    "DataCleaner",
    "DuplicateDetector",
    "ValidationRuleEngine",
    "validate_enrollment_consistency",
    "IndicatorCalculator",
    "DataConsolidator",
    "ReportGenerator",
    "ValidationPipeline",
]
