"""
Synthetic Educational Data Generator for the Education Data Validation Toolkit.

Generates three realistic Excel workbooks in `data/input/`:
- Country_A.xlsx (Republic of Aurelia, CTA) - 150 records
- Country_B.xlsx (Kingdom of Borealis, CTB) - 150 records
- Country_C.xlsx (Federation of Cyrenia, CTC) - 150 records

Total records: 450
- 18 records seeded with blocking ERROR anomalies (6 per country)
- 11 records seeded with non-blocking WARNING anomalies (3 in A, 4 in B, 4 in C)
- 421 completely clean records
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
import pandas as pd


COUNTRIES = {
    "Country_A.xlsx": {
        "code": "CTA",
        "name": "Republic of Aurelia",
        "regions": ["North", "South", "East", "West", "Central", "Capital District"],
        "inst_prefix": "CTA-SCH",
        "school_prefix": "Aurelia Public Academy",
        "seed": 101,
    },
    "Country_B.xlsx": {
        "code": "CTB",
        "name": "Kingdom of Borealis",
        "regions": ["Highlands", "Lowlands", "Coastal", "Metropolitan", "Eastern Valley"],
        "inst_prefix": "CTB-INS",
        "school_prefix": "Borealis National School",
        "seed": 202,
    },
    "Country_C.xlsx": {
        "code": "CTC",
        "name": "Federation of Cyrenia",
        "regions": ["Maritime", "Savannah", "Central Plateau", "Delta", "Northern Frontier"],
        "inst_prefix": "CTC-EDU",
        "school_prefix": "Cyrenia Regional Institute",
        "seed": 303,
    },
}

LEVELS = [
    ("ISCED_1_PRIMARY", "6-11"),
    ("ISCED_2_LOWER_SECONDARY", "12-14"),
    ("ISCED_3_UPPER_SECONDARY", "15-17"),
]

YEARS = [2022, 2023, 2024]


def _build_clean_records(country_cfg: dict[str, Any], num_records: int = 150) -> list[dict[str, Any]]:
    """Build deterministic clean records for a country without triggering YoY or ratio warnings."""
    rng = np.random.default_rng(country_cfg["seed"])
    records: list[dict[str, Any]] = []

    # 50 distinct institution-level combinations across 3 years (50 * 3 = 150 records)
    for unit_idx in range(1, 51):
        inst_id = f"{country_cfg['inst_prefix']}-{1000 + unit_idx:04d}"
        inst_name = f"{country_cfg['school_prefix']} #{unit_idx:02d}"
        region = country_cfg["regions"][(unit_idx - 1) % len(country_cfg["regions"])]
        level_code, age_group = LEVELS[(unit_idx - 1) % len(LEVELS)]

        base_total = int(rng.integers(240, 950))
        base_female_share = float(rng.uniform(0.46, 0.54))

        for yr_offset, year in enumerate(YEARS):
            # Mild 1% to 6% organic variation year over year so clean rows never exceed 50% YoY threshold
            growth_factor = 1.0 + (yr_offset * 0.03)
            total_enroll = int(round(base_total * growth_factor))
            female_enroll = int(round(total_enroll * base_female_share))
            male_enroll = total_enroll - female_enroll

            # Student-teacher ratio safely around 18-32
            st_ratio = float(rng.uniform(18.0, 32.0))
            teachers = max(8, int(round(total_enroll / st_ratio)))

            # Classrooms safely around 25-40 students per classroom
            classrooms = max(6, int(round(total_enroll / float(rng.uniform(26.0, 38.0)))))

            # Age-appropriate enrollment (82% to 96% of total enrollment)
            age_app = int(round(total_enroll * float(rng.uniform(0.82, 0.96))))

            # School-age population so GER stays in [65%, 112%]
            ger_target = float(rng.uniform(0.72, 1.08))
            school_pop = max(age_app, int(round(total_enroll / ger_target)))

            declared_female_pct = round((female_enroll / total_enroll) * 100.0, 2)
            declared_str = round(total_enroll / teachers, 2)
            declared_ger = round((total_enroll / school_pop) * 100.0, 2)

            records.append(
                {
                    "country_code": country_cfg["code"],
                    "country_name": country_cfg["name"],
                    "year": year,
                    "institution_id": inst_id,
                    "institution_name": inst_name,
                    "region": region,
                    "education_level": level_code,
                    "age_group": age_group,
                    "total_enrollment": total_enroll,
                    "male_enrollment": male_enroll,
                    "female_enrollment": female_enroll,
                    "teachers_total": teachers,
                    "classrooms_total": classrooms,
                    "age_appropriate_enrollment": age_app,
                    "school_age_population": school_pop,
                    "declared_female_pct": declared_female_pct,
                    "declared_student_teacher_ratio": declared_str,
                    "declared_ger": declared_ger,
                }
            )
    return records


def _inject_country_a_anomalies(records: list[dict[str, Any]]) -> None:
    """
    Inject 6 ERROR records and 3 WARNING records in Country_A.xlsx.
    Note: Excel row = index + 2 (Row 1 is header).
    """
    # ERROR 1: Excel Row 12 (index 10) -> Missing institution_id (matches specification table)
    records[10]["institution_id"] = None

    # ERROR 2: Excel Row 19 (index 17) -> Enrollment inconsistency 500 != 280 + 190 (matches specification table)
    records[17]["total_enrollment"] = 500
    records[17]["male_enrollment"] = 280
    records[17]["female_enrollment"] = 190
    records[17]["age_appropriate_enrollment"] = 430
    records[17]["school_age_population"] = 520
    records[17]["declared_female_pct"] = 38.0
    records[17]["declared_student_teacher_ratio"] = round(500 / records[17]["teachers_total"], 2)
    records[17]["declared_ger"] = round((500 / 520) * 100.0, 2)

    # ERROR 3: Excel Row 28 (index 26) -> Missing critical metric total_enrollment
    records[26]["total_enrollment"] = None

    # ERROR 4: Excel Row 37 (index 35) -> Negative male_enrollment
    records[35]["male_enrollment"] = -45
    records[35]["female_enrollment"] = 250
    records[35]["total_enrollment"] = 205
    records[35]["age_appropriate_enrollment"] = 180
    records[35]["declared_female_pct"] = round((250 / 205) * 100.0, 2)
    records[35]["declared_student_teacher_ratio"] = round(205 / records[35]["teachers_total"], 2)
    records[35]["declared_ger"] = round((205 / records[35]["school_age_population"]) * 100.0, 2)

    # ERROR 5: Excel Row 46 (index 44) -> age_appropriate_enrollment exceeds total_enrollment
    records[44]["total_enrollment"] = 400
    records[44]["male_enrollment"] = 200
    records[44]["female_enrollment"] = 200
    records[44]["age_appropriate_enrollment"] = 465
    records[44]["school_age_population"] = 500
    records[44]["declared_female_pct"] = 50.0
    records[44]["declared_student_teacher_ratio"] = round(400 / records[44]["teachers_total"], 2)
    records[44]["declared_ger"] = 80.0

    # ERROR 6: Excel Row 68 (index 66) -> Invalid age_group for ISCED_1_PRIMARY
    records[66]["education_level"] = "ISCED_1_PRIMARY"
    records[66]["age_group"] = "15-17"

    # WARNING 1: Excel Row 82 (index 80) -> Declared indicator mismatch (85.0% vs 78.0%)
    records[80]["total_enrollment"] = 500
    records[80]["female_enrollment"] = 390
    records[80]["male_enrollment"] = 110
    records[80]["age_appropriate_enrollment"] = 440
    records[80]["school_age_population"] = 540
    records[80]["declared_female_pct"] = 85.0  # True is 78.0% (diff = 7.0 pp)
    records[80]["declared_student_teacher_ratio"] = round(500 / records[80]["teachers_total"], 2)
    records[80]["declared_ger"] = round((500 / 540) * 100.0, 2)

    # WARNING 2: Excel Row 95 (index 93) -> Extreme student-teacher ratio (> 75.0)
    records[93]["teachers_total"] = 3
    records[93]["declared_student_teacher_ratio"] = round(records[93]["total_enrollment"] / 3, 2)

    # WARNING 3: Excel Row 110 (index 108) -> Missing optional region
    records[108]["region"] = None

    # Clean normalization test on Excel Row 125 (index 123): alias "Primary" and whitespace string number
    records[123]["education_level"] = "Primary"
    records[123]["age_group"] = "6-11"
    records[123]["total_enrollment"] = f" {records[123]['total_enrollment']} "


def _inject_country_b_anomalies(records: list[dict[str, Any]]) -> None:
    """
    Inject 6 ERROR records and 4 WARNING records in Country_B.xlsx.
    """
    # WARNING 1: Excel Row 8 (index 6) -> Unusually high teachers_total (matches specification table)
    records[6]["teachers_total"] = 310
    records[6]["declared_student_teacher_ratio"] = round(records[6]["total_enrollment"] / 310, 2)

    # ERROR 1: Excel Row 16 (index 14) -> Invalid text data type in numeric column
    records[14]["total_enrollment"] = "approx 420"

    # ERROR 2: Excel Row 25 (index 23) -> Enrollment inconsistency (500 != 550 + 100)
    records[23]["total_enrollment"] = 500
    records[23]["male_enrollment"] = 550
    records[23]["female_enrollment"] = 100
    records[23]["age_appropriate_enrollment"] = 420
    records[23]["school_age_population"] = 550
    records[23]["declared_female_pct"] = 20.0
    records[23]["declared_student_teacher_ratio"] = round(500 / records[23]["teachers_total"], 2)
    records[23]["declared_ger"] = round((500 / 550) * 100.0, 2)

    # ERROR 3: Excel Row 34 (index 32) -> Exact duplicate of Excel Row 33 (index 31)
    records[32] = dict(records[31])

    # ERROR 4: Excel Row 49 (index 47) -> Invalid education_level category
    records[47]["education_level"] = "ISCED_9_UNCLASSIFIED"

    # ERROR 5: Excel Row 63 (index 61) -> Missing country_code
    records[61]["country_code"] = None

    # ERROR 6: Excel Row 74 (index 72) -> Conflicting duplicate of Excel Row 73 (index 71)
    records[72] = dict(records[71])
    records[72]["total_enrollment"] = records[71]["total_enrollment"] + 60
    records[72]["male_enrollment"] = records[71]["male_enrollment"] + 30
    records[72]["female_enrollment"] = records[71]["female_enrollment"] + 30
    records[72]["declared_female_pct"] = round(
        (records[72]["female_enrollment"] / records[72]["total_enrollment"]) * 100.0, 2
    )
    records[72]["declared_student_teacher_ratio"] = round(
        records[72]["total_enrollment"] / records[72]["teachers_total"], 2
    )
    records[72]["declared_ger"] = round(
        (records[72]["total_enrollment"] / records[72]["school_age_population"]) * 100.0, 2
    )

    # WARNING 2: Excel Row 86 (index 84) -> Zero teachers with positive enrollment (zero denominator)
    records[84]["teachers_total"] = 0
    records[84]["declared_student_teacher_ratio"] = None

    # WARNING 3: Excel Row 98 (index 96) -> Extreme classroom density (> 90 students per classroom)
    records[96]["classrooms_total"] = 2

    # WARNING 4: Excel Row 120 (index 118, year 2023 -> index 119 is 2024):
    # Let's make index 119 (Excel Row 121, year 2024) have a +75% YoY enrollment jump over 2023 (index 118)
    prev_total = records[118]["total_enrollment"]
    new_total = int(round(prev_total * 1.75))
    new_female = int(round(new_total * 0.5))
    new_male = new_total - new_female
    records[119]["total_enrollment"] = new_total
    records[119]["female_enrollment"] = new_female
    records[119]["male_enrollment"] = new_male
    records[119]["teachers_total"] = max(15, int(round(new_total / 25.0)))
    records[119]["classrooms_total"] = max(12, int(round(new_total / 32.0)))
    records[119]["age_appropriate_enrollment"] = int(round(new_total * 0.88))
    records[119]["school_age_population"] = int(round(new_total * 1.05))
    records[119]["declared_female_pct"] = round((new_female / new_total) * 100.0, 2)
    records[119]["declared_student_teacher_ratio"] = round(new_total / records[119]["teachers_total"], 2)
    records[119]["declared_ger"] = round((new_total / records[119]["school_age_population"]) * 100.0, 2)


def _inject_country_c_anomalies(records: list[dict[str, Any]]) -> None:
    """
    Inject 6 ERROR records and 4 WARNING records in Country_C.xlsx.
    """
    # ERROR 1: Excel Row 14 (index 12) -> Year out of range (2099)
    records[12]["year"] = 2099

    # WARNING 1: Excel Row 24 (index 22) -> Unknown region category (matches specification table)
    records[22]["region"] = "Unknown_Zone_99"

    # ERROR 2: Excel Row 31 (index 29) -> Negative classrooms_total
    records[29]["classrooms_total"] = -3

    # ERROR 3: Excel Row 42 (index 40) -> Enrollment inconsistency (750 != 360 + 350)
    records[40]["total_enrollment"] = 750
    records[40]["male_enrollment"] = 360
    records[40]["female_enrollment"] = 350
    records[40]["age_appropriate_enrollment"] = 680
    records[40]["school_age_population"] = 800
    records[40]["declared_female_pct"] = round((350 / 750) * 100.0, 2)
    records[40]["declared_student_teacher_ratio"] = round(750 / records[40]["teachers_total"], 2)
    records[40]["declared_ger"] = round((750 / 800) * 100.0, 2)

    # ERROR 4: Excel Row 53 (index 51) -> Missing school year
    records[51]["year"] = None

    # ERROR 5: Excel Row 67 (index 65) -> Unparseable year format string
    records[65]["year"] = "202X"

    # ERROR 6: Excel Row 81 (index 79) -> Unknown country code
    records[79]["country_code"] = "XYZ"

    # WARNING 2: Excel Row 96 (index 94) -> Suspicious Gross Enrollment Rate (> 150%)
    records[94]["school_age_population"] = int(round(records[94]["total_enrollment"] / 1.72))
    records[94]["declared_ger"] = round(
        (records[94]["total_enrollment"] / records[94]["school_age_population"]) * 100.0, 2
    )

    # WARNING 3: Excel Row 112 (index 110) -> Declared GER mismatch
    records[110]["declared_ger"] = round(records[110]["declared_ger"] + 9.5, 2)

    # WARNING 4: Excel Row 128 (index 126) -> Zero classrooms with positive enrollment
    records[126]["classrooms_total"] = 0


def _write_styled_workbook(filepath: Path, records: list[dict[str, Any]], country_cfg: dict[str, Any]) -> None:
    """Write `education_data` and `indicator_data` sheets to an Excel workbook with clean styling."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    df_edu = pd.DataFrame(records)

    # Build a summary indicator_data sheet by education_level for the country
    ind_rows = []
    for level_code, _ in LEVELS:
        ind_rows.append(
            {
                "country_code": country_cfg["code"],
                "education_level": level_code,
                "reference_year": 2024,
                "target_female_share_pct": 50.0,
                "benchmark_student_teacher_ratio": 25.0,
                "official_gross_enrollment_benchmark": 95.0,
            }
        )
    df_ind = pd.DataFrame(ind_rows)

    with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
        df_edu.to_excel(writer, sheet_name="education_data", index=False)
        df_ind.to_excel(writer, sheet_name="indicator_data", index=False)

    wb = openpyxl.load_workbook(filepath)
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, name="Calibri", size=11)

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        ws.freeze_panes = "A2"
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = col[0].column_letter
            ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 36)

    wb.save(filepath)


def generate_all_sample_data(output_dir: Path | str | None = None) -> list[Path]:
    """Generate Country_A.xlsx, Country_B.xlsx, and Country_C.xlsx in `data/input/`."""
    root_dir = Path(__file__).resolve().parents[1]
    target_dir = Path(output_dir) if output_dir else (root_dir / "data" / "input")
    target_dir.mkdir(parents=True, exist_ok=True)

    generated_paths: list[Path] = []
    for filename, cfg in COUNTRIES.items():
        records = _build_clean_records(cfg, num_records=150)
        if filename == "Country_A.xlsx":
            _inject_country_a_anomalies(records)
        elif filename == "Country_B.xlsx":
            _inject_country_b_anomalies(records)
        elif filename == "Country_C.xlsx":
            _inject_country_c_anomalies(records)

        out_path = target_dir / filename
        _write_styled_workbook(out_path, records, cfg)
        generated_paths.append(out_path)

    return generated_paths


if __name__ == "__main__":
    paths = generate_all_sample_data()
    print("Generated sample educational workbooks:")
    for p in paths:
        print(f" - {p}")
