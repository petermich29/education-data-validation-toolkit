"""
Excel and CSV file discovery and ingestion with provenance tracking.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path
import openpyxl
import pandas as pd

from .config import Anomaly, ValidationConfig

logger = logging.getLogger(__name__)


@dataclass
class ReadResult:
    """Result of reading an input Excel workbook or CSV file."""

    filepath: Path
    source_file: str
    sheet_name: str
    dataframe: pd.DataFrame | None
    indicator_dataframe: pd.DataFrame | None = None
    available_sheets: list[str] = field(default_factory=list)
    anomalies: list[Anomaly] = field(default_factory=list)
    success: bool = True


class ExcelReader:
    """Reads Excel (.xlsx) and CSV (.csv) datasets while preserving row provenance."""

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()

    def discover_files(self, input_path: Path | str) -> list[Path]:
        """Discover all valid .xlsx and .csv files in a directory or single file path."""
        path = Path(input_path)
        if not path.exists():
            raise FileNotFoundError(f"Input path does not exist: {path}")

        if path.is_file():
            if path.suffix.lower() in {".xlsx", ".csv"} and not path.name.startswith("~$"):
                return [path]
            return []

        files: list[Path] = []
        for ext in ("*.xlsx", "*.csv"):
            for candidate in sorted(path.glob(ext)):
                if not candidate.name.startswith("~$"):
                    files.append(candidate)
        return sorted(files, key=lambda p: p.name.lower())

    def read_file(
        self,
        filepath: Path | str,
        strict_sheet: bool = True,
    ) -> ReadResult:
        """
        Read a single Excel or CSV file, attach provenance columns
        (`source_file`, `sheet_name`, `source_excel_row`), and report structural sheet errors.
        """
        path = Path(filepath)
        source_file = path.name
        expected_sheet = self.config.expected_sheet

        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        if path.suffix.lower() == ".csv":
            return self._read_csv(path, source_file)
        if path.suffix.lower() == ".xlsx":
            return self._read_excel(path, source_file, expected_sheet, strict_sheet=strict_sheet)

        raise ValueError(f"Unsupported file format: {path.suffix}")

    def _read_csv(self, path: Path, source_file: str) -> ReadResult:
        anomalies: list[Anomaly] = []
        try:
            df = pd.read_csv(path, dtype=object)
        except pd.errors.EmptyDataError:
            anomalies.append(
                Anomaly(
                    source_file=source_file,
                    sheet_name="csv",
                    excel_row=1,
                    institution_id=None,
                    variable="FILE",
                    observed_value="Empty CSV",
                    rule_id="EMPTY_DATASET",
                    severity="ERROR",
                    message=f"File '{source_file}' contains no columns or data.",
                    suggestion="Verify that the exported CSV file is not empty.",
                )
            )
            return ReadResult(
                filepath=path,
                source_file=source_file,
                sheet_name="csv",
                dataframe=None,
                available_sheets=["csv"],
                anomalies=anomalies,
                success=False,
            )

        df = self._attach_provenance(df, source_file=source_file, sheet_name="csv")
        return ReadResult(
            filepath=path,
            source_file=source_file,
            sheet_name="csv",
            dataframe=df,
            available_sheets=["csv"],
            anomalies=anomalies,
            success=True,
        )

    def _read_excel(
        self,
        path: Path,
        source_file: str,
        expected_sheet: str,
        strict_sheet: bool = True,
    ) -> ReadResult:
        anomalies: list[Anomaly] = []
        try:
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            sheet_names = list(wb.sheetnames)
            wb.close()
        except Exception as exc:
            anomalies.append(
                Anomaly(
                    source_file=source_file,
                    sheet_name=expected_sheet,
                    excel_row=1,
                    institution_id=None,
                    variable="FILE",
                    observed_value=str(exc),
                    rule_id="CORRUPTED_WORKBOOK",
                    severity="ERROR",
                    message=f"Unable to open Excel workbook '{source_file}': {exc}",
                    suggestion="Ensure the file is a valid .xlsx workbook.",
                )
            )
            return ReadResult(
                filepath=path,
                source_file=source_file,
                sheet_name=expected_sheet,
                dataframe=None,
                available_sheets=[],
                anomalies=anomalies,
                success=False,
            )

        target_sheet = expected_sheet
        if expected_sheet not in sheet_names:
            severity = "ERROR" if strict_sheet else self.config.get_severity("MISSING_EXPECTED_SHEET", "WARNING")
            anomalies.append(
                Anomaly(
                    source_file=source_file,
                    sheet_name=expected_sheet,
                    excel_row=1,
                    institution_id=None,
                    variable="SHEET",
                    observed_value=", ".join(sheet_names) if sheet_names else "None",
                    rule_id="MISSING_EXPECTED_SHEET",
                    severity=severity,
                    message=(
                        f"Expected sheet '{expected_sheet}' was not found in '{source_file}'. "
                        f"Available sheets: {sheet_names}."
                    ),
                    suggestion=f"Rename the primary data sheet to '{expected_sheet}'.",
                )
            )
            if strict_sheet or not sheet_names:
                return ReadResult(
                    filepath=path,
                    source_file=source_file,
                    sheet_name=expected_sheet,
                    dataframe=None,
                    available_sheets=sheet_names,
                    anomalies=anomalies,
                    success=False,
                )
            target_sheet = sheet_names[0]

        df = pd.read_excel(path, sheet_name=target_sheet, dtype=object, engine="openpyxl")
        df = self._attach_provenance(df, source_file=source_file, sheet_name=target_sheet)

        indicator_df: pd.DataFrame | None = None
        if "indicator_data" in sheet_names:
            try:
                indicator_df = pd.read_excel(path, sheet_name="indicator_data", dtype=object, engine="openpyxl")
            except Exception as exc:
                logger.warning("Could not read optional sheet 'indicator_data' in %s: %s", source_file, exc)

        return ReadResult(
            filepath=path,
            source_file=source_file,
            sheet_name=target_sheet,
            dataframe=df,
            indicator_dataframe=indicator_df,
            available_sheets=sheet_names,
            anomalies=anomalies,
            success=True,
        )

    @staticmethod
    def _attach_provenance(df: pd.DataFrame, source_file: str, sheet_name: str) -> pd.DataFrame:
        """Attach source file, sheet name, and 1-based Excel row index."""
        out = df.copy()
        out["source_file"] = source_file
        out["sheet_name"] = sheet_name
        # Header is row 1 in Excel; first data row (DataFrame index 0) is Excel row 2
        out["source_excel_row"] = [int(i) + 2 for i in range(len(out))]
        return out
