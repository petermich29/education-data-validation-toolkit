# Synthetic Sample Data Guide

The synthetic workbooks located in `data/input/` (`Country_A.xlsx`, `Country_B.xlsx`, and `Country_C.xlsx`) are generated deterministically by `scripts/generate_sample_data.py`.

## Purpose
These files simulate national educational statistical returns from three fictional countries:
- **Country_A.xlsx** (`CTA` — *Republic of Aurelia*): 150 institutional records across 2022–2024 and ISCED levels 1–3.
- **Country_B.xlsx** (`CTB` — *Kingdom of Borealis*): 150 institutional records across 2022–2024 and ISCED levels 1–3.
- **Country_C.xlsx** (`CTC` — *Federation of Cyrenia*): 150 institutional records across 2022–2024 and ISCED levels 1–3.

## Planted Anomalies for Quality Assurance Demonstration
To demonstrate the validation rules of the toolkit, realistic data quality issues are intentionally seeded into specific rows:
1. **Missing Identifiers & Values (`ERROR` / `WARNING`)**: Missing `institution_id`, missing `total_enrollment`, and missing `region`.
2. **Enrollment Discrepancies (`ERROR`)**: Rows where `total_enrollment != male_enrollment + female_enrollment`.
3. **Invalid Data Types & Negative Numbers (`ERROR`)**: Text strings inside numeric cells (e.g., `"approx 420"`) and negative student or classroom counts.
4. **Age-Appropriate Enrollment Bounds (`ERROR`)**: `age_appropriate_enrollment` exceeding `total_enrollment`, or mismatched `age_group` for the declared ISCED education level.
5. **Logical Key Duplicates (`ERROR`)**: Exact and conflicting duplicate rows sharing the same `(country_code, year, institution_id, education_level)` key.
6. **Classification & Nomenclature Errors (`ERROR` / `WARNING`)**: Unrecognized `region` or invalid `education_level` codes.
7. **Statistical Outliers & Suspicious Rates (`WARNING`)**: Extreme student-teacher ratios, unusually high teacher counts, zero teachers/classrooms with active enrollment, and large year-over-year enrollment swings (>50%).
8. **Declared vs. Recalculated Indicator Mismatches (`WARNING`)**: Discrepancies between reported percentage/ratio indicators and recalculated values.

## Regenerating Sample Data
Run from the repository root:
```bash
python scripts/generate_sample_data.py
```
