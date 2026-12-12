#!/usr/bin/env python3
"""Create gnaf.school_naplan and load the latest extracted NAPLAN CSV."""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import execute_values


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS gnaf.school_naplan (
    acara_sml_id BIGINT NOT NULL,
    school_name TEXT NOT NULL,
    calendar_year SMALLINT NOT NULL,
    year_level SMALLINT NOT NULL,
    reading NUMERIC(6, 2),
    writing NUMERIC(6, 2),
    numeracy NUMERIC(6, 2),
    grammar NUMERIC(6, 2),
    spelling NUMERIC(6, 2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (acara_sml_id, calendar_year, year_level),
    CONSTRAINT school_naplan_year_level_check CHECK (year_level IN (3, 5, 7, 9))
);

CREATE INDEX IF NOT EXISTS idx_school_naplan_school_year
    ON gnaf.school_naplan (acara_sml_id, calendar_year);
CREATE INDEX IF NOT EXISTS idx_school_naplan_name
    ON gnaf.school_naplan (school_name);
"""

EXPECTED_HEADERS = [
    "ACARA School ID",
    "School Name",
    "Year",
    "Reading",
    "Writing",
    "Numeracy",
    "Grammar",
    "Spelling",
]


def nullable_score(value: str) -> float | None:
    value = value.strip()
    if not value or value in ("-", "—", "N/A"):
        return None
    return float(value)


def read_rows(csv_path: Path, calendar_year: int) -> list[tuple]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != EXPECTED_HEADERS:
            raise ValueError(
                f"Unexpected CSV headers: {reader.fieldnames}; expected {EXPECTED_HEADERS}"
            )

        rows: list[tuple] = []
        keys: set[tuple[int, int]] = set()
        for line_number, row in enumerate(reader, start=2):
            school_id = int(row["ACARA School ID"])
            school_name = row["School Name"].strip()
            year_level = int(row["Year"])
            if not school_name:
                raise ValueError(f"Missing school name on CSV line {line_number}")
            if year_level not in (3, 5, 7, 9):
                raise ValueError(
                    f"Invalid NAPLAN year level {year_level} on CSV line {line_number}"
                )

            key = (school_id, year_level)
            if key in keys:
                raise ValueError(
                    f"Duplicate school/year row for {school_id}, Year {year_level} "
                    f"on CSV line {line_number}"
                )
            keys.add(key)

            rows.append(
                (
                    school_id,
                    school_name,
                    calendar_year,
                    year_level,
                    nullable_score(row["Reading"]),
                    nullable_score(row["Writing"]),
                    nullable_score(row["Numeracy"]),
                    nullable_score(row["Grammar"]),
                    nullable_score(row["Spelling"]),
                )
            )
    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create gnaf.school_naplan and replace one year's data from CSV."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path("naplan_2026_playwright.csv"),
        help="NAPLAN CSV path.",
    )
    parser.add_argument(
        "--calendar-year",
        type=int,
        default=2026,
        help="Calendar year to assign to all CSV rows.",
    )
    args = parser.parse_args()
    if not args.csv.exists():
        parser.error(f"CSV file not found: {args.csv}")
    return args


def main() -> int:
    args = parse_args()
    load_dotenv()
    rows = read_rows(args.csv, args.calendar_year)
    if not rows:
        raise ValueError(f"No rows found in {args.csv}")

    connection = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "gnaf_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
    )
    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(CREATE_TABLE_SQL)
                cursor.execute(
                    "DELETE FROM gnaf.school_naplan WHERE calendar_year = %s",
                    (args.calendar_year,),
                )
                execute_values(
                    cursor,
                    """
                    INSERT INTO gnaf.school_naplan (
                        acara_sml_id,
                        school_name,
                        calendar_year,
                        year_level,
                        reading,
                        writing,
                        numeracy,
                        grammar,
                        spelling
                    ) VALUES %s
                    """,
                    rows,
                    page_size=1000,
                )
                cursor.execute(
                    """
                    SELECT
                        COUNT(*) AS row_count,
                        COUNT(DISTINCT acara_sml_id) AS school_count
                    FROM gnaf.school_naplan
                    WHERE calendar_year = %s
                    """,
                    (args.calendar_year,),
                )
                row_count, school_count = cursor.fetchone()
    finally:
        connection.close()

    print(
        f"Loaded {row_count} NAPLAN rows for {school_count} schools "
        f"into gnaf.school_naplan for {args.calendar_year}."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, psycopg2.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
