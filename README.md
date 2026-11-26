# Education Data Validation & Consolidation Toolkit

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Pandas](https://img.shields.io/badge/Pandas-2.0%2B-150458.svg?logo=pandas)](https://pandas.pydata.org/)
[![OpenPyXL](https://img.shields.io/badge/OpenPyXL-3.1%2B-217346.svg)](https://openpyxl.readthedocs.io/)
[![Pytest](https://img.shields.io/badge/Tests-20%20passed-2ea44f.svg?logo=pytest)](tests/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A Python-based toolkit for automating the validation, quality control, cleaning, indicator verification, and consolidation of educational statistical data collected from multiple Excel workbooks and CSV files.

> **Disclaimer**: This is an independent portfolio project demonstrating practical skills in statistical data processing, Excel automation, data validation, and quality assurance. All datasets included in this repository are 100% synthetic and created exclusively for demonstration and testing purposes.

---

## Key Features

- **Automated Multi-File Excel & CSV Ingestion**: Discovers and reads national workbooks from `data/input/` while preserving 1-based Excel row provenance (`source_file`, `sheet_name`, `source_excel_row`).
- **Structural & Schema Validation**: Verifies mandatory columns, detects missing worksheets, maps column aliases or slight header misspellings, and distinguishes blocking structural errors from informational notices.
- **Non-Destructive Data Cleaning**: Normalizes whitespace, numeric formatting (e.g., `"1,200"`, `" 620 "`), academic year ranges, and ISCED level aliases without ever silently replacing missing values with zero.
- **Statistical & Demographic Consistency Rules**:
  - **Gender enrollment identity**: $N_{\text{total}} = N_{\text{male}} + N_{\text{female}}$
  - **Official age-group bounds**: $0 \le N_{\text{official age}} \le N_{\text{total}}$
  - **ISCED education level and age-bracket alignment** (`6-11`, `12-14`, `15-17`)
  - **Composite logical key duplicate detection**: `(country_code, year, institution_id, education_level)` separating exact duplicates, conflicting duplicates, and cross-year metadata inconsistencies
  - **Longitudinal year-over-year (YoY) enrollment variation checks** (±50%) and statistical outlier flagging without automatic record deletion
- **Educational Indicator Calculation & Cross-Verification**:
  - **Female Enrollment Proportion (%)**: $P_f = \dfrac{N_{\text{female}}}{N_{\text{total}}} \times 100$
  - **Student-Teacher Ratio**: $R_{et} = \dfrac{N_{\text{students}}}{N_{\text{teachers}}}$
  - **Gross Enrollment Rate (GER / TBS, %)**: $\text{GER} = \dfrac{N_{\text{total}}}{N_{\text{school-age pop}}} \times 100$ (supporting valid rates > 100%)
  - Zero-denominator protection and automatic comparison between declared and recalculated indicators
- **Multi-Source Consolidation & Analyst-Ready Reports**: Exports formatted multi-sheet Excel reports (`validation_report.xlsx`, `consolidated_data.xlsx`), statistical CSV (`consolidated_data.csv`), JSON metrics (`quality_summary.json`), and execution logs (`execution_log.txt`).

---

## Statistical Formulas & Validation Identities

### 1. Demographic & Enrollment Consistency
Every institutional record must satisfy gender additivity and official school-age bounds:

$$
N_{\text{total}} = N_{\text{male}} + N_{\text{female}}
$$

$$
0 \le N_{\text{official age}} \le N_{\text{total}}
$$

### 2. Core Educational Indicators
Indicators are calculated whenever denominators are strictly positive ($> 0$):

- **Proportion of Female Students Enrolled (%)**:

$$
P_f = \frac{N_{\text{female}}}{N_{\text{total}}} \times 100
$$

- **Student-Teacher Ratio**:

$$
R_{et} = \frac{N_{\text{students}}}{N_{\text{teachers}}}
$$

- **Gross Enrollment Rate (GER / TBS, %)**:

$$
\text{GER} = \frac{N_{\text{total}}}{N_{\text{school-age pop}}} \times 100
$$

---

## Workflow Architecture

```mermaid
flowchart LR
    subgraph Input["National Submissions (data/input/)"]
        A1["Country_A.xlsx\n(150 records)"]
        A2["Country_B.xlsx\n(150 records)"]
        A3["Country_C.xlsx\n(150 records)"]
    end

    subgraph Engine["Python Data Validation Engine (src/education_validator/)"]
        B1["ExcelReader &\nSchemaValidator"] --> B2["DataCleaner &\nType Normalizer"]
        B2 --> B3["ValidationRuleEngine &\nDuplicateDetector"]
        B3 --> B4["IndicatorCalculator &\nDataConsolidator"]
    end

    subgraph Outputs["Deliverables (outputs/)"]
        C1["consolidated_data.xlsx\n& consolidated_data.csv"]
        C2["validation_report.xlsx\n(6 worksheets)"]
        C3["quality_summary.json\n& execution_log.txt"]
    end

    Input --> Engine --> Outputs
```

---

## Repository Structure

```text
education-data-validation-toolkit/
│
├── data/
│   ├── input/
│   │   ├── Country_A.xlsx              # Synthetic dataset: Republic of Aurelia (CTA)
│   │   ├── Country_B.xlsx              # Synthetic dataset: Kingdom of Borealis (CTB)
│   │   └── Country_C.xlsx              # Synthetic dataset: Federation of Cyrenia (CTC)
│   ├── reference/
│   │   ├── schema.json                 # Configurable schema, rules, thresholds & severities
│   │   └── classifications.json        # Authorized countries, regions, ISCED levels & age groups
│   └── sample/
│       └── README.md                   # Guide to the synthetic data and seeded anomalies
│
├── src/
│   └── education_validator/
│       ├── __init__.py
│       ├── config.py                   # Configuration loader & Anomaly dataclass
│       ├── excel_reader.py             # Workbook/CSV discovery & provenance tagging
│       ├── schema_validator.py         # Header, alias, fuzzy-match & structural checks
│       ├── data_cleaner.py             # Safe string, category & numeric normalization
│       ├── validation_rules.py         # Statistical, demographic & outlier rules
│       ├── duplicate_detector.py       # Composite logical key duplicate detection
│       ├── indicator_calculator.py     # Indicator calculation & declared-value verification
│       ├── data_consolidator.py        # Multi-country fusion & Valid/Rejected partitioning
│       ├── report_generator.py         # Styled Excel, CSV & JSON report generation
│       └── pipeline.py                 # End-to-end 7-stage pipeline orchestrator
│
├── tests/
│   ├── test_excel_reader.py
│   ├── test_schema_validator.py
│   ├── test_validation_rules.py
│   ├── test_indicators.py
│   └── test_consolidation.py
│
├── outputs/
│   ├── consolidated_data.xlsx          # Pre-generated consolidated valid dataset (Excel)
│   ├── consolidated_data.csv           # Pre-generated consolidated valid dataset (CSV)
│   ├── validation_report.xlsx          # Pre-generated 6-sheet quality control report
│   ├── quality_summary.json            # Pre-generated JSON execution & quality summary
│   └── execution_log.txt               # Pre-generated timestamped execution log
│
├── docs/
│   ├── data_dictionary.md              # Full variable definitions and domain constraints
│   ├── validation_rules.md             # Catalog of all 24 validation checks and severities
│   └── methodology.md                  # Statistical data processing & QA methodology
│
├── scripts/
│   ├── generate_sample_data.py         # Reproducible generator for Country_A/B/C.xlsx
│   └── run_validation.py               # CLI entry point for running the pipeline
│
├── .gitignore
├── requirements.txt
├── pyproject.toml
├── LICENSE
└── README.md
```

---

## Installation

### Prerequisites
- Python **3.11+**

### Setup
```bash
# 1. Clone the repository
git clone https://github.com/petermich29/education-data-validation-toolkit.git
cd education-data-validation-toolkit

# 2. (Optional) Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## Quick Start & CLI Usage

### 1. Run the Validation & Consolidation Pipeline
Execute the complete workflow across all workbooks in `data/input/`:

```bash
python scripts/run_validation.py \
    --input data/input/ \
    --output outputs/ \
    --config data/reference/schema.json
```

### Example Terminal Output
```text
EDUCATION DATA VALIDATION TOOLKIT
=================================

Input files detected:       3
Files successfully read:    3
Total records:              450
Valid records:              421
Records with errors:        18
Records with warnings:      11

Validation rules executed:  24
Errors detected:            18
Warnings detected:          17

Consolidation:                SUCCESS

Generated files:
- consolidated_data.xlsx
- consolidated_data.csv
- validation_report.xlsx
- quality_summary.json
- execution_log.txt

Process completed.
```

### 2. Regenerate Synthetic Sample Workbooks (Optional)
```bash
python scripts/generate_sample_data.py
```

### 3. Run the Automated Test Suite
```bash
pytest
```

---

## Generated Reports (`outputs/`)

After execution, the `outputs/` folder contains five deliverables:

1. **`validation_report.xlsx`** — Comprehensive 6-worksheet Excel quality report formatted for statisticians:
   - `Summary`: High-level execution KPIs and anomaly counts broken down by rule and severity.
   - `Errors`: Blocking anomalies (`ERROR`) with source filename, sheet, exact 1-based Excel row number, institution ID, variable, observed value, violated rule ID, explanation, and remediation suggestion.
   - `Warnings`: Non-blocking anomalies (`WARNING` / `INFO`) such as extreme student-teacher ratios, YoY enrollment jumps, unknown regional labels, or declared-vs-recalculated indicator discrepancies.
   - `Validated_Data`: All accepted records (421 clean records + 11 records with non-blocking warnings = 432 consolidated rows) enriched with calculated indicators.
   - `Rejected_Data`: The 18 rejected records accompanied by `rejection_rules` and `rejection_reasons`.
   - `Country_Statistics`: Country-level aggregation of submission quality, acceptance rates, enrollment totals, and average indicators.
2. **`consolidated_data.xlsx`** — Clean multi-country dataset ready for Excel analysis (`Validated_Data` and `Country_Statistics`).
3. **`consolidated_data.csv`** — Flat UTF-8 CSV export for ingestion into R, Stata, SAS, Python, or BI tools.
4. **`quality_summary.json`** — Machine-readable summary of execution metrics, rule violations, and country statistics.
5. **`execution_log.txt`** — Detailed timestamped audit trail of the run.

### Sample Anomalies Detected in `validation_report.xlsx`

| File | Excel Row | Variable | Rule Violated | Severity | Message |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `Country_A.xlsx` | 12 | `institution_id` | `MISSING_IDENTIFIER` | `ERROR` | Mandatory identifier `'institution_id'` is missing at row 12. |
| `Country_A.xlsx` | 19 | `total_enrollment` | `ENROLLMENT_CONSISTENCY` | `ERROR` | Total enrollment (500) does not equal male (280) + female (190) = 470 (discrepancy: +30). |
| `Country_B.xlsx` | 8 | `teachers_total` | `EXTREME_TEACHERS_COUNT` | `WARNING` | Unusually high teacher count (310) exceeds threshold (250). |
| `Country_C.xlsx` | 24 | `region` | `UNKNOWN_REGION_CATEGORY` | `WARNING` | Region `'Unknown_Zone_99'` is not in the official administrative region list for country `'CTC'`. |

---

## Documentation

- [**Data Dictionary**](docs/data_dictionary.md) — Input variables, calculated indicators, types, and provenance attributes.
- [**Validation Rules Catalog**](docs/validation_rules.md) — Detailed specification of all structural, demographic, duplicate, outlier, and indicator rules.
- [**Methodology**](docs/methodology.md) — Statistical engineering principles and 7-stage pipeline architecture.

---

## License

Released under the [MIT License](LICENSE).
