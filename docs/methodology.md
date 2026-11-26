# Statistical Processing & Quality Control Methodology

This document describes the architectural principles, statistical quality assurance methodology, and data lineage rules implemented in the **Education Data Validation & Consolidation Toolkit**.

---

## 1. Design Principles for Statistical Production

International and national educational statistical agencies collect annual survey returns from heterogeneous Excel workbooks submitted by regional ministries or individual institutions. Manual verification of these spreadsheets is time-consuming, error-prone, and non-reproducible.

This toolkit implements five foundational statistical engineering principles:

1. **Immutability of Source Data**: Original submissions in `data/input/` are opened strictly in read-only mode. All transformations occur on in-memory copies and write to `outputs/`.
2. **Row-Level Provenance & Traceability**: Every ingested row is immediately tagged with `(source_file, sheet_name, source_excel_row)`, preserving the exact 1-based Excel row index across normalization, validation, indicator enrichment, and consolidation.
3. **Zero Silent Imputation**: Missing enrollment or resource counts are **never** silently replaced by `0`. Imputing `0` for a missing cell corrupts summary totals, pupil-teacher ratios, and Gross Enrollment Rates. Missing values are explicitly classified (`MISSING_IDENTIFIER`, `MISSING_CRITICAL_VALUE`, `MISSING_OPTIONAL_VALUE`).
4. **Separation of Blocking Errors from Outliers**:
   - **Blocking Errors (`ERROR`)** violate mathematical identities (such as $N_{\text{total}} \neq N_{\text{male}} + N_{\text{female}}$), structural schemas, or primary keys. Records with one or more `ERROR`s are quarantined into `Rejected_Data` with detailed rejection reasons.
   - **Outliers & Warnings (`WARNING`)** highlight unusual values (e.g., pupil-teacher ratio > 75, year-over-year enrollment jump > 50%, or discrepancy between declared and recalculated indicators). They are **never automatically deleted**; they remain in `Validated_Data` tagged as `VALID_WITH_WARNINGS` and are surfaced in the `Warnings` sheet for subject-matter review.
5. **Externalized, Declarative Configuration**: Schema definitions, column aliases, rule toggles, numerical thresholds, severity levels, and ISCED classifications reside in `data/reference/schema.json` and `data/reference/classifications.json`.

---

## 2. Seven-Stage Processing Pipeline

```mermaid
flowchart LR
    A["1. Excel/CSV Ingestion\n(ExcelReader)"] --> B["2. Structural Validation\n(SchemaValidator)"]
    B --> C["3. Normalization & Types\n(DataCleaner)"]
    C --> D["4. Domain & Duplicate Rules\n(ValidationRuleEngine +\nDuplicateDetector)"]
    D --> E["5. Indicator Calculation\n(IndicatorCalculator)"]
    E --> F["6. Multi-Country Consolidation\n(DataConsolidator)"]
    F --> G["7. Excel / CSV / JSON Reports\n(ReportGenerator)"]
```

### Stage 1 — Ingestion & Provenance (`excel_reader.py`)
- Automatically scans `data/input/` for `.xlsx` and `.csv` files (ignoring temporary Excel lock files `~$*`).
- Verifies presence of the expected worksheet (`education_data`) and optional benchmark sheets (`indicator_data`).
- Computes `source_excel_row = dataframe_index + 2` (accounting for the 1-based Excel header row).

### Stage 2 — Structural Schema Verification (`schema_validator.py`)
- Verifies that the dataset is non-empty (`EMPTY_DATASET`).
- Matches raw headers against canonical column names, configured aliases (`column_aliases`), and high-confidence fuzzy matches (`difflib.get_close_matches` with similarity ≥ 0.82), emitting `MISSPELLED_COLUMN_NAME` warnings when non-standard headers are mapped.
- Flags missing mandatory columns (`MISSING_REQUIRED_COLUMN`) as blocking errors and unexpected columns (`UNEXPECTED_EXTRA_COLUMN`) as informational notices.

### Stage 3 — Normalization & Safe Type Conversion (`data_cleaner.py`)
- Strips leading/trailing whitespace from string attributes and normalizes empty strings to `None`/`NaN`.
- Harmonizes education level aliases (e.g., `"Primary"` → `"ISCED_1_PRIMARY"`).
- Parses formatted numeric strings (such as `" 620 "` or `"1,200"`) and academic year strings (`"2023-2024"` → `2023`).
- Records `INVALID_DATA_TYPE` or `INVALID_YEAR_FORMAT` errors whenever a cell contains unparseable text (e.g., `"approx 420"` or `"202X"`), preventing double-penalization in downstream missing-value checks.

### Stage 4 — Statistical & Entity Integrity Rules (`validation_rules.py`, `duplicate_detector.py`)
- Evaluates logical key uniqueness on `(country_code, year, institution_id, education_level)`, distinguishing exact duplicates (`EXACT_DUPLICATE`), conflicting duplicates (`CONFLICTING_DUPLICATE`), and cross-row institutional metadata conflicts (`INSTITUTION_METADATA_INCONSISTENCY`).
- Enforces demographic consistency:

$$
N_{\text{total}} = N_{\text{male}} + N_{\text{female}}
$$

$$
0 \le N_{\text{official age}} \le N_{\text{total}}
$$

- Enforces non-negativity, ISCED age-bracket alignment, outlier thresholds, and longitudinal year-over-year variation limits (±50%):

$$
\Delta_{\text{YoY}} = \frac{N_{t} - N_{t-1}}{N_{t-1}} \times 100
$$

### Stage 5 — Indicator Calculation & Verification (`indicator_calculator.py`)
Recalculates core educational indicators whenever denominators are strictly positive:

1. **Female Enrollment Proportion (%)**:

$$
P_f = \frac{N_{\text{female}}}{N_{\text{total}}} \times 100
$$

2. **Student-Teacher Ratio**:

$$
R_{et} = \frac{N_{\text{total}}}{N_{\text{teachers}}}
$$

3. **Gross Enrollment Rate (GER / TBS, %)**:

$$
\text{GER} = \frac{N_{\text{total}}}{N_{\text{school-age pop}}} \times 100
$$

*Note*: Because total enrollment includes under-age and over-age students (e.g., grade repeaters or late entrants), GER can legitimately exceed 100% and is only flagged for review if it falls outside the plausibility interval `[15%, 150%]`.

4. **Declared vs. Recalculated Comparison**: If the input file provides declared indicators (`declared_female_pct`, `declared_student_teacher_ratio`, `declared_ger`), the engine compares them against recalculated values:

$$
\varepsilon = \lvert I_{\text{declared}} - I_{\text{recalculated}} \rvert
$$

and emits `DECLARED_INDICATOR_MISMATCH` warnings when $\varepsilon$ exceeds configured tolerances (`1.0` percentage point or `0.5` ratio units).

### Stage 6 — Multi-Country Consolidation (`data_consolidator.py`)
- Concatenates all schema-compatible national datasets.
- Partitions records into `Validated_Data` (0 blocking `ERROR`s) and `Rejected_Data` (≥ 1 blocking `ERROR`).
- Computes country-level quality and educational summary indicators (`Country_Statistics`).

### Stage 7 — Multi-Format Reporting (`report_generator.py`)
- Produces formatted Excel workbooks (`validation_report.xlsx` with 6 tabs and `consolidated_data.xlsx`), statistical CSV (`consolidated_data.csv`), machine-readable quality metrics (`quality_summary.json`), and a timestamped audit log (`execution_log.txt`).
