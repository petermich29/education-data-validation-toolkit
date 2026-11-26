# Validation Rules Reference — Education Data Validation & Consolidation Toolkit

All validation rules, thresholds, and severity assignments are externalized in `data/reference/schema.json` and `data/reference/classifications.json`.

---

## 1. Severity Levels & Routing Policy

| Severity | Meaning | Consolidation Routing |
| :--- | :--- | :--- |
| **`ERROR`** | Blocking structural, demographic, or logical inconsistency that invalidates statistical aggregation. | Record is excluded from `Validated_Data` (`consolidated_data.xlsx` / `.csv`) and routed to `Rejected_Data` with explicit `rejection_rules` and `rejection_reasons`. |
| **`WARNING`** | Suspicious outlier, missing secondary attribute, or discrepancy between declared and recalculated indicators requiring analyst review. | Record is **never automatically deleted**; it is retained in `Validated_Data` with `validation_status = "VALID_WITH_WARNINGS"` and listed in the `Warnings` worksheet of `validation_report.xlsx`. |
| **`INFO`** | Non-critical structural notice (e.g., extra column present in workbook). | Record is retained in `Validated_Data` and logged for template harmonization. |

---

## 2. Catalog of Validation Rules

### A. Structural & Schema Rules (`schema_validator.py`, `excel_reader.py`)

| Rule ID | Default Severity | Description & Trigger Condition | Remediation Suggestion |
| :--- | :---: | :--- | :--- |
| `CORRUPTED_WORKBOOK` | `ERROR` | Workbook file cannot be parsed by OpenPyXL. | Re-export a valid `.xlsx` workbook. |
| `MISSING_EXPECTED_SHEET` | `ERROR` | Expected sheet (`education_data`) is missing from the workbook. | Rename the primary data worksheet to `education_data`. |
| `EMPTY_DATASET` | `ERROR` | Worksheet or CSV file contains 0 data rows or 0 columns. | Populate the template with institutional records. |
| `MISSING_REQUIRED_COLUMN` | `ERROR` | One or more required columns from `schema.json` are absent after alias and fuzzy matching. | Restore missing mandatory columns to the worksheet header. |
| `MISSPELLED_COLUMN_NAME` | `WARNING` | Column header uses a non-standard alias or slight misspelling (e.g., `school_id`, `total_enrolment`) that was automatically mapped to a canonical column. | Standardize the column header name in future submissions. |
| `UNEXPECTED_EXTRA_COLUMN` | `INFO` | Workbook contains additional columns not defined in required or optional schema lists. | Remove unrequested columns or update `schema.json` if newly introduced. |

### B. Missing Value Rules (`validation_rules.py`)

> **Statistical Policy**: Missing values are **never** silently imputed as `0`, as doing so would distort averages, ratios, and enrollment totals.

| Rule ID | Default Severity | Description & Trigger Condition | Remediation Suggestion |
| :--- | :---: | :--- | :--- |
| `MISSING_IDENTIFIER` | `ERROR` | Mandatory logical key component (`country_code`, `year`, `institution_id`, or `education_level`) is empty/null. | Obtain the missing identifier from the national registry. |
| `MISSING_CRITICAL_VALUE` | `ERROR` | Core enrollment metric (`total_enrollment`, `male_enrollment`, or `female_enrollment`) is empty/null. | Request official enrollment counts from the reporting institution. |
| `MISSING_OPTIONAL_VALUE` | `WARNING` | Secondary attribute (`region`, `institution_name`, `teachers_total`, or `classrooms_total`) is empty/null. | Complete the attribute from administrative records if available. |

### C. Data Type & Range Rules (`data_cleaner.py`, `validation_rules.py`)

| Rule ID | Default Severity | Description & Trigger Condition | Remediation Suggestion |
| :--- | :---: | :--- | :--- |
| `INVALID_DATA_TYPE` | `ERROR` | Numeric field contains unparseable text (e.g., `"approx 420"`) or non-integer decimals in a count column. | Replace text annotations with exact integer counts. |
| `INVALID_YEAR_FORMAT` | `ERROR` | `year` column contains an invalid string (e.g., `"202X"`) that cannot be parsed as a 4-digit year. | Enter a 4-digit integer year (e.g., `2024`). |
| `YEAR_OUT_OF_RANGE` | `ERROR` | Parsed `year` falls outside the configured `[min_year, max_year]` interval (`[2015, 2026]`). | Correct the typographical error in the school year. |
| `NEGATIVE_VALUE` | `ERROR` | Any count variable (`total_enrollment`, `male_enrollment`, `female_enrollment`, `teachers_total`, `classrooms_total`, `age_appropriate_enrollment`, `school_age_population`) is < 0. | Replace negative values with non-negative counts. |

### D. Demographic & Operational Consistency Rules (`validation_rules.py`)

The fundamental demographic consistency equations verified for every record are:

$$
N_{\text{total}} = N_{\text{male}} + N_{\text{female}}
$$

$$
0 \le N_{\text{official age}} \le N_{\text{total}}
$$

| Rule ID | Default Severity | Description & Trigger Condition | Remediation Suggestion |
| :--- | :---: | :--- | :--- |
| `ENROLLMENT_CONSISTENCY` | `ERROR` | Violates fundamental identity $N_{\text{total}} = N_{\text{male}} + N_{\text{female}}$. | Reconcile gender breakdown against total enrollment. |
| `AGE_ENROLLMENT_EXCEEDS_TOTAL` | `ERROR` | `age_appropriate_enrollment > total_enrollment` ($N_{\text{official age}} > N_{\text{total}}$). | Verify official-age student count and total enrollment. |
| `ZERO_TEACHERS_WITH_ENROLLMENT` | `WARNING` | `total_enrollment > 0` while `teachers_total == 0`. | Check whether missing teacher data was coded as `0`. |
| `ZERO_CLASSROOMS_WITH_ENROLLMENT` | `WARNING` | `total_enrollment > 0` while `classrooms_total == 0`. | Check whether classroom infrastructure data was coded as `0`. |

### E. Duplicate & Entity Integrity Rules (`duplicate_detector.py`)

| Rule ID | Default Severity | Description & Trigger Condition | Remediation Suggestion |
| :--- | :---: | :--- | :--- |
| `EXACT_DUPLICATE` | `ERROR` | Multiple rows share the same `(country_code, year, institution_id, education_level)` key with identical metrics. | Remove the redundant duplicate row. |
| `CONFLICTING_DUPLICATE` | `ERROR` | Multiple rows share the same `(country_code, year, institution_id, education_level)` key with different enrollment or resource counts. | Adjudicate which row reflects the authoritative institutional return. |
| `INSTITUTION_METADATA_INCONSISTENCY` | `WARNING` | The same `(country_code, institution_id)` is reported under different administrative `region` names across rows. | Harmonize the institution's administrative region assignment. |

### F. Classification & Nomenclature Rules (`validation_rules.py`)

| Rule ID | Default Severity | Description & Trigger Condition | Remediation Suggestion |
| :--- | :---: | :--- | :--- |
| `UNKNOWN_COUNTRY_CODE` | `ERROR` | `country_code` is not listed in `classifications.json`. | Use an authorized country code (`CTA`, `CTB`, `CTC`). |
| `INVALID_EDUCATION_LEVEL` | `ERROR` | `education_level` (after alias normalization) is not a valid ISCED code in `classifications.json`. | Map the level to `ISCED_1_PRIMARY`, `ISCED_2_LOWER_SECONDARY`, or `ISCED_3_UPPER_SECONDARY`. |
| `INVALID_AGE_GROUP` | `ERROR` | `age_group` is unrecognized or mismatches the official age bracket of the row's `education_level` (e.g., `15-17` reported for `ISCED_1_PRIMARY`). | Align `age_group` with the ISCED level's official age range (`6-11`, `12-14`, `15-17`). |
| `UNKNOWN_REGION_CATEGORY` | `WARNING` | `region` is not found in the country's registered administrative regions in `classifications.json`. | Correct region spelling or add new administrative division to `classifications.json`. |

### G. Statistical Outlier & Longitudinal Rules (`validation_rules.py`)

| Rule ID | Default Severity | Description & Trigger Condition | Remediation Suggestion |
| :--- | :---: | :--- | :--- |
| `EXTREME_ENROLLMENT` | `WARNING` | `total_enrollment > 5000` (configurable via `max_enrollment_warning`). | Confirm figure is for a single establishment, not a district total. |
| `EXTREME_TEACHERS_COUNT` | `WARNING` | `teachers_total > 250` (configurable via `max_teachers_warning`). | Check whether non-teaching staff or district totals were included. |
| `EXTREME_STUDENT_TEACHER_RATIO` | `WARNING` | Pupil-teacher ratio $R_{et} < 5.0$ or $R_{et} > 75.0$. | Verify enrollment and active full-time teacher headcount. |
| `EXTREME_CLASSROOM_DENSITY` | `WARNING` | Students per classroom $D_{\text{class}} > 90.0$. | Check whether double-shift instruction explains high classroom density. |
| `SUSPICIOUS_GROSS_ENROLLMENT_RATE` | `WARNING` | Gross Enrollment Rate $\text{GER} < 15.0\%$ or $\text{GER} > 150.0\%$. Note: GER between 100% and 150% is accepted without warning. | Verify the catchment `school_age_population` denominator. |
| `ABNORMAL_YOY_VARIATION` | `WARNING` | Year-over-year relative change $\Delta_{\text{YoY}} = \frac{N_t - N_{t-1}}{N_{t-1}} \times 100$ exceeds ±50.0%. | Confirm whether a school merger, split, or data entry error occurred. |

### H. Indicator Verification Rules (`indicator_calculator.py`)

| Rule ID | Default Severity | Description & Trigger Condition | Remediation Suggestion |
| :--- | :---: | :--- | :--- |
| `INDICATOR_ZERO_DENOMINATOR` | `WARNING` | Denominator (`total_enrollment`, `teachers_total`, or `school_age_population`) is `0`, preventing ratio/rate calculation. | Verify denominator; indicator is safely set to `NaN`. |
| `DECLARED_INDICATOR_MISMATCH` | `WARNING` | Absolute difference $\lvert I_{\text{declared}} - I_{\text{recalculated}} \rvert$ exceeds configured tolerance (`1.0` percentage point or `0.5` ratio units). | Use the recalculated indicator derived from validated raw counts. |
