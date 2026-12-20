"""WHO Mortality Database raw files: an SQLite extract for the 23 countries, and the death counts computed from it.

Field meanings follow WHO's documentation of the raw files: Deaths1 is all ages, and for the age formats 00, 01 and 02
the columns Deaths9 to Deaths21 are the five-year groups 15-19 to 75-79. Sex is 1 (male), 2 (female) or 9 (not stated).
List 103 is the detailed ICD-10 list at three characters and list 104 the one at four characters.
"""

from __future__ import annotations

import csv
import io
import sqlite3
import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from round2.common import COUNTRIES, sha256_file

PARTS = [f"morticd10_part{i}.zip" for i in range(1, 7)]
CODES_FILE = "mort_country_codes.zip"
BASE_URL = "https://cdn.who.int/media/docs/default-source/world-health-data-platform/mortality-raw-data/"
AGE_STARTS = list(range(15, 80, 5))
AGE_FORMATS = {"00", "01", "02"}
DETAILED = {"103", "104"}
FIRST_YEAR = 2000


def age_column(start: int) -> str:
    return f"d{9 + (start - 15) // 5}"


def extract(folder: Path, database: Path) -> sqlite3.Connection:
    """Copy the national ICD-10 rows of the 23 countries from 2000 on into SQLite, once per set of raw files."""
    checksums = {name: sha256_file(folder / name) for name in [*PARTS, CODES_FILE]}
    stamp = ";".join(f"{k}={v}" for k, v in checksums.items())
    if database.exists():
        connection = sqlite3.connect(database)
        try:
            if connection.execute("SELECT value FROM meta WHERE key='files'").fetchone() == (stamp,):
                return connection
        except sqlite3.OperationalError:
            pass
        connection.close()
        database.unlink()
    check_country_codes(folder / CODES_FILE)
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    create(connection)
    for name in PARTS:
        with zipfile.ZipFile(folder / name) as archive, archive.open(archive.namelist()[0]) as raw:
            insert(connection, csv.DictReader(io.TextIOWrapper(raw, "latin-1", newline="")), name)
    connection.execute("CREATE INDEX cell ON deaths (country, year, sex, code3)")
    connection.execute("INSERT INTO meta VALUES ('files', ?)", (stamp,))
    connection.commit()
    return connection


def check_country_codes(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        text = archive.read(archive.namelist()[0]).decode("latin-1")
    names = {int(r["country"]): r["name"] for r in csv.DictReader(io.StringIO(text))}
    for iso3, (name, number) in COUNTRIES.items():
        if names.get(number) != name:
            raise ValueError(
                f"country code {number} is {names.get(number)!r} in WHO's table, expected {name!r} ({iso3})"
            )


def create(connection: sqlite3.Connection) -> None:
    ages = ", ".join(f"{age_column(a)} REAL" for a in AGE_STARTS)
    connection.execute("CREATE TABLE meta (key TEXT, value TEXT)")
    connection.execute(
        "CREATE TABLE deaths (country INTEGER, year INTEGER, list TEXT, cause TEXT, code3 TEXT, sex INTEGER, "
        f"frmat TEXT, d1 REAL, {ages}, file TEXT)"
    )


def insert(connection: sqlite3.Connection, rows: Iterable[dict[str, str]], file: str) -> None:
    numbers = {str(number) for _, number in COUNTRIES.values()}
    columns = [f"Deaths{age_column(a)[1:]}" for a in AGE_STARTS]
    marks = ",".join("?" * (9 + len(AGE_STARTS)))

    def wanted() -> Iterable[tuple[Any, ...]]:
        for r in rows:
            if r["Country"] not in numbers or r["Admin1"] or r["SubDiv"] or int(r["Year"]) < FIRST_YEAR:
                continue
            ages = [float(r[c] or 0) for c in columns]
            yield (int(r["Country"]), int(r["Year"]), r["List"], r["Cause"], r["Cause"][:3], int(r["Sex"]),
                   r["Frmat"], float(r["Deaths1"] or 0), *ages, file)  # fmt: skip

    connection.executemany(f"INSERT INTO deaths VALUES ({marks})", wanted())


def detailed_years(connection: sqlite3.Connection) -> dict[int, dict[int, str]]:
    """For every country the years reported in one detailed list whose causes add up to all causes, with the list."""
    out: dict[int, dict[int, str]] = {}
    query = (
        "SELECT country, year, MIN(list), MAX(list), SUM(CASE WHEN cause='AAA' THEN d1 ELSE 0 END), "
        "SUM(CASE WHEN cause='AAA' THEN 0 ELSE d1 END) FROM deaths GROUP BY country, year"
    )
    for country, year, low, high, total, parts in connection.execute(query):
        if low == high and low in DETAILED and total > 0 and abs(total - parts) < 0.5:
            out.setdefault(country, {})[year] = low
    return out


def count(
    connection: sqlite3.Connection, country: int, year: int, sex: int, code: str, age: int | None
) -> dict[str, Any]:
    """Deaths coded to a three-character category, with what the reader of the files has to add up."""
    column = age_column(age) if age else "d1"
    sexes = "sex IN (1, 2, 9)" if sex == 0 else f"sex = {int(sex)}"
    rows = connection.execute(
        f"SELECT cause, sex, frmat, {column}, d1, file FROM deaths WHERE country=? AND year=? AND code3=? AND {sexes}",
        (country, year, code),
    ).fetchall()
    causes = sorted({r[0] for r in rows})
    if not causes:
        reading = "none"
    elif len(causes) > 1:
        reading = "several codes"
    else:
        reading = "one three-character code" if len(causes[0]) == 3 else "one four-character code"
    return {
        "deaths": sum(r[3] for r in rows),
        "unspecified_sex": sum(r[4] for r in rows if r[1] == 9),
        "formats": sorted({r[2] for r in rows}),
        "causes": causes,
        "rows": len(rows),
        "reading": reading,
        "files": sorted({r[5] for r in rows}),
    }


def codes_with(
    connection: sqlite3.Connection, country: int, year: int, sex: int, age: int | None, least: int
) -> list[str]:
    """Three-character codes with at least ``least`` deaths in the cell."""
    column = age_column(age) if age else "d1"
    sexes = "sex IN (1, 2)" if sex == 0 else f"sex = {int(sex)}"
    query = (
        f"SELECT code3, SUM({column}) FROM deaths WHERE country=? AND year=? AND cause != 'AAA' AND {sexes} "
        "GROUP BY code3 ORDER BY code3"
    )
    return [code for code, total in connection.execute(query, (country, year)) if total >= least]
