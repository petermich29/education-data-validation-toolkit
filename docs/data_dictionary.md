# Data Dictionary — Education Data Validation & Consolidation Toolkit

This document defines the variables, data types, domain constraints, and calculated indicators used in the `education_data` primary collection sheet and the consolidated analytical outputs.

---

## 1. Input Schema (`education_data` Sheet)

Each record represents the annual statistical return of one educational institution for a specific academic year and ISCED level of education.

| Variable | Type | Required | Domain / Format Constraints | Description |
| :--- | :--- | :---: | :--- | :--- |
| `country_code` | String | Yes | Authorized 3-letter country code (`CTA`, `CTB`, `CTC`) | Standardized code identifying the reporting country. |
| `country_name` | String | Yes | Free text (e.g., *Republic of Aurelia*) | Official name of the reporting country. |
| `year` | Integer | Yes | Four-digit integer in `[2015, 2026]` (or `YYYY-YYYY` normalized to start year) | Reference academic year of the statistical survey. |
| `institution_id` | String | Yes | Non-empty alphanumeric identifier (e.g., `CTA-SCH-1001`) | Unique national identifier of the educational establishment. |
| `institution_name` | String | Yes | Non-empty string | Official name of the educational establishment. |
| `region` | String | Yes | Must belong to the country's official administrative region list in `classifications.json` | Sub-national administrative region where the institution is located. |
| `education_level` | Category | Yes | `ISCED_1_PRIMARY`, `ISCED_2_LOWER_SECONDARY`, `ISCED_3_UPPER_SECONDARY` | Level of education following ISCED classification. |
| `age_group` | Category | Optional | `6-11` (ISCED 1), `12-14` (ISCED 2), `15-17` (ISCED 3) | Official theoretical school-age bracket for the reported level. |
| `total_enrollment` | Integer | Yes | Integer ≥ 0; must satisfy $N_{\text{total}} = N_{\text{male}} + N_{\text{female}}$ | Total number of students enrolled in the institution at the given level. |
| `male_enrollment` | Integer | Yes | Integer ≥ 0 | Number of male students enrolled. |
| `female_enrollment` | Integer | Yes | Integer ≥ 0 | Number of female students enrolled. |
| `teachers_total` | Integer | Yes | Integer ≥ 0 (`> 0` expected when `total_enrollment > 0`) | Total active teaching staff assigned to this education level. |
| `classrooms_total` | Integer | Yes | Integer ≥ 0 (`> 0` expected when `total_enrollment > 0`) | Total physical classrooms available for instruction. |
| `age_appropriate_enrollment` | Integer | Yes | Integer ≥ 0; must satisfy $N_{\text{official age}} \le N_{\text{total}}$ | Number of enrolled students whose age falls within the official age bracket for the level. |
| `school_age_population` | Integer | Yes | Integer > 0 | Estimated catchment population in the official school-age bracket. |
| `declared_female_pct` | Float | Optional | Percentage in `[0.0, 100.0]` | Optional institution-reported percentage of female enrollment (used for cross-verification). |
| `declared_student_teacher_ratio` | Float | Optional | Ratio > 0.0 | Optional institution-reported pupil-teacher ratio (used for cross-verification). |
| `declared_ger` | Float | Optional | Percentage > 0.0 | Optional institution-reported Gross Enrollment Rate (used for cross-verification). |

---

## 2. Composite Logical Key

A record is uniquely identified across national submissions by the 4-attribute composite key:

$$
\text{Logical Key} = (\text{country code},\ \text{year},\ \text{institution ID},\ \text{education level})
$$

In terms of schema columns: `country_code + year + institution_id + education_level`.

- **Multi-year / multi-level reporting**: The same `institution_id` may legitimately appear across multiple rows if the rows correspond to different `year` values or different `education_level` categories.
- **Duplicate violation**: Two rows sharing the exact same 4-tuple are flagged as `EXACT_DUPLICATE` (if all numeric counts are identical) or `CONFLICTING_DUPLICATE` (if enrollment or resource counts diverge).

---

## 3. Calculated Statistical Indicators & Provenance Columns

During processing, the toolkit enriches each record with recalculated statistical indicators and full audit provenance.

### Mathematical Definitions

1. **Proportion of Female Students Enrolled ($P_f$)**:

$$
P_f = \frac{N_{\text{female}}}{N_{\text{total}}} \times 100
$$

2. **Student-Teacher Ratio ($R_{et}$)**:

$$
R_{et} = \frac{N_{\text{total}}}{N_{\text{teachers}}}
$$

3. **Gross Enrollment Rate ($\text{GER} / \text{TBS}$)**:

$$
\text{GER} = \frac{N_{\text{total}}}{N_{\text{school-age pop}}} \times 100
$$

4. **Official-Age Enrollment Share ($P_{\text{age}}$)**:

$$
P_{\text{age}} = \frac{N_{\text{official age}}}{N_{\text{total}}} \times 100
$$

5. **Classroom Student Density ($D_{\text{class}}$)**:

$$
D_{\text{class}} = \frac{N_{\text{total}}}{N_{\text{classrooms}}}
$$

### Output Columns Reference

| Output Column | Type | Formula / Source | Statistical Notes |
| :--- | :--- | :--- | :--- |
| `female_enrollment_pct` | Float | $P_f = \frac{N_{\text{female}}}{N_{\text{total}}} \times 100$ | Computed only when `total_enrollment > 0`. Set to `NaN` if denominator is zero or missing. |
| `student_teacher_ratio` | Float | $R_{et} = \frac{N_{\text{total}}}{N_{\text{teachers}}}$ | Pupil-teacher headcount ratio. Set to `NaN` and flagged if `teachers_total == 0`. |
| `gross_enrollment_rate` | Float | $\text{GER} = \frac{N_{\text{total}}}{N_{\text{school-age pop}}} \times 100$ | Gross Enrollment Rate (GER / TBS). May legitimately exceed 100% due to early/late entry and grade repetition. |
| `age_appropriate_share_pct` | Float | $P_{\text{age}} = \frac{N_{\text{official age}}}{N_{\text{total}}} \times 100$ | Share of enrolled students who are within the official age group for the education level. |
| `students_per_classroom` | Float | $D_{\text{class}} = \frac{N_{\text{total}}}{N_{\text{classrooms}}}$ | Average student density per physical classroom. |
| `source_file` | String | Original workbook filename | Preserves traceability back to the submitted national file (e.g., `Country_A.xlsx`). |
| `sheet_name` | String | Original worksheet name | Worksheet from which the row was ingested (e.g., `education_data`). |
| `source_excel_row` | Integer | Original 1-based Excel row index | Exact row number in the original workbook (header = row 1, first data record = row 2). |
| `validation_status` | String | `VALID`, `VALID_WITH_WARNINGS`, or `REJECTED` | Quality gate decision determining whether the record enters the consolidated dataset. |
