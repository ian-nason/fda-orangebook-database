#!/usr/bin/env python3
"""Builder for the datapond FDA Orange Book database (fda-orangebook).

Downloads the current official Orange Book bulk data ZIP from the FDA
"Orange Book Data Files" page, parses the three tilde-delimited ASCII files
(products.txt, patent.txt, exclusivity.txt), and loads them losslessly into a
single DuckDB file with `_metadata`/`_columns` dictionary tables.

Preservation rules (deliberate, documented):
  * Every source data row is loaded exactly once, byte-for-byte, including
    exact-duplicate rows (the FDA files legitimately repeat some exclusivity
    rows; they are preserved and measured, never deduplicated).
  * Identifiers (appl_no, product_no, patent_no) stay TEXT so leading zeros
    survive.
  * Source date text is preserved verbatim; a parsed DATE companion column
    (`*_parsed`) is added for convenience and is NULL only for blank values or
    the documented sentinel "Approved Prior to Jan 1, 1982".
  * `source_line` records each row's physical line number in its source file
    (header = line 1), so the original file order and duplicate copies remain
    addressable.

Provenance honesty: this is a NEW, fresh-implementation build of the current
edition. It does not reproduce the discarded 2026-10 bulk build (whose source
ZIP identity is recorded in evidence/source-receipt.json for comparison only).

Run:  uv run python build.py [--zip data/EOBZIP.zip] [--db fda-orangebook.duckdb]
Exit status 0 only if every validation gate passes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
SOURCE_PAGE = "https://www.fda.gov/drugs/drug-approvals-and-databases/orange-book-data-files"
ZIP_URL = "https://www.fda.gov/media/76860/download?attachment"
PRE_1982_SENTINEL = "Approved Prior to Jan 1, 1982"
# Identity of the discarded ZIP behind the old private 2026-10 build (context only).
DISCARDED_ZIP = {
    "bytes": 1104034,
    "sha256": "d4dbc9d85df4fbd78c5e448f130a55b05054f529d2054a46df10735437792241",
    "note": "historical 2026-10 bulk build source; discarded without an immutable locator; NOT this build's source",
}

# source file -> (table name, date columns to parse)
FILES = {
    "products.txt": ("products", ["Approval_Date"]),
    "patent.txt": ("patent", ["Patent_Expire_Date_Text", "Submission_Date"]),
    "exclusivity.txt": ("exclusivity", ["Exclusivity_Date"]),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def norm_col(name: str) -> str:
    """Source header -> database column name (lower snake; ';' and spaces -> '_')."""
    out = name.strip().lower()
    for ch in ";, /-":
        out = out.replace(ch, "_")
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_")


def parse_date(text: str) -> dt.date | None:
    """Parse the Orange Book date format 'Mon D, YYYY'. Blank or the pre-1982
    sentinel return None; anything else unparseable raises."""
    if text == "" or text == PRE_1982_SENTINEL:
        return None
    return dt.datetime.strptime(text, "%b %d, %Y").date()


@dataclass
class ParsedFile:
    name: str
    header: list[str]
    rows: list[list[str]]  # in source order, duplicates preserved
    physical_lines: int  # header + data lines
    crlf_terminated_final_line: bool
    stats: dict = field(default_factory=dict)


def parse_orange_book_file(path: Path) -> ParsedFile:
    """Strict parser for one tilde-delimited Orange Book ASCII file.

    Hard-fails (ValueError) on non-ASCII bytes, blank interior lines, or any
    row whose field count differs from the header: the build must never ship a
    partially parsed table.
    """
    raw = path.read_bytes()
    text = raw.decode("ascii")  # source is documented ASCII; fail loudly otherwise
    terminated = text.endswith("\r\n")
    segments = text.split("\r\n")
    if terminated:
        segments = segments[:-1]
    if "\n" in text.replace("\r\n", ""):
        raise ValueError(f"{path.name}: bare LF line terminator found")
    if not segments:
        raise ValueError(f"{path.name}: empty file")
    header = segments[0].split("~")
    if len(set(header)) != len(header):
        raise ValueError(f"{path.name}: duplicate header names")
    rows: list[list[str]] = []
    for lineno, line in enumerate(segments[1:], start=2):
        if line == "":
            raise ValueError(f"{path.name}:{lineno}: blank data line")
        fields = line.split("~")
        if len(fields) != len(header):
            raise ValueError(
                f"{path.name}:{lineno}: {len(fields)} fields, expected {len(header)}"
            )
        rows.append(fields)
    dup = Counter("~".join(r) for r in rows)
    groups = {k: v for k, v in dup.items() if v > 1}
    stats = {
        "raw_bytes": len(raw),
        "physical_lines": len(segments),
        "data_rows": len(rows),
        "excluded_lines": 0,  # strict parser: any exclusion raises instead
        "duplicate_row_groups": len(groups),
        "duplicate_excess_rows": sum(v - 1 for v in groups.values()),
        "duplicate_multiplicities": dict(Counter(groups.values())),
    }
    return ParsedFile(path.name, header, rows, len(segments), terminated, stats)


def download_zip(dest: Path, receipt_path: Path) -> dict:
    """Download the current Orange Book ZIP, write an evidence receipt."""
    import urllib.request

    req = urllib.request.Request(ZIP_URL, headers={"User-Agent": "datapond-build/0.1 (dataset archival)"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
        headers = {k.lower(): v for k, v in resp.headers.items()}
    dest.write_bytes(data)
    receipt = {
        "source_page": SOURCE_PAGE,
        "url": ZIP_URL,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "last_modified": headers.get("last-modified"),
        "content_disposition": headers.get("content-disposition"),
        "retrieved_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "discarded_predecessor_zip": DISCARDED_ZIP,
        "matches_discarded_predecessor": hashlib.sha256(data).hexdigest() == DISCARDED_ZIP["sha256"],
    }
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def build(zip_path: Path, db_path: Path, evidence_dir: Path) -> dict:
    import duckdb

    evidence_dir.mkdir(parents=True, exist_ok=True)
    receipt_path = evidence_dir / "source-receipt.json"
    if not zip_path.exists():
        receipt = download_zip(zip_path, receipt_path)
    elif receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if receipt["sha256"] != sha256_file(zip_path):
            raise SystemExit("source-receipt.json does not match the local ZIP; delete one and rerun")
    else:
        raise SystemExit("local ZIP exists without a receipt; delete it to re-download with provenance")

    edition = None
    cd = receipt.get("content_disposition") or ""
    if "EOBZIP_" in cd:
        edition = cd.split("EOBZIP_")[1].split(".zip")[0]  # e.g. 2026_11

    extract_dir = zip_path.parent / "extracted"
    extract_dir.mkdir(exist_ok=True)
    with ZipFile(zip_path) as z:
        names = sorted(z.namelist())
        if set(names) != set(FILES):
            raise SystemExit(f"unexpected ZIP members: {names}")
        z.extractall(extract_dir)

    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path), config={
        "threads": "1", "memory_limit": "256MiB", "max_temp_directory_size": "256MiB",
    })
    validation: dict = {
        "built_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "edition_label": edition,
        "source": receipt,
        "tables": {},
        "gates": {},
    }

    parsed: dict[str, ParsedFile] = {}
    for fname, (table, date_cols) in FILES.items():
        pf = parse_orange_book_file(extract_dir / fname)
        parsed[fname] = pf
        cols = [norm_col(c) for c in pf.header]
        decls = ", ".join(f'"{c}" VARCHAR' for c in cols)
        extra = "".join(f', "{norm_col(c)}_parsed" DATE' for c in date_cols)
        con.execute(f'CREATE TABLE "{table}" ({decls}{extra}, source_line INTEGER)')
        date_idx = [pf.header.index(c) for c in date_cols]
        batch = []
        placeholders = ", ".join(["?"] * (len(cols) + len(date_cols) + 1))
        for n, row in enumerate(pf.rows, start=2):
            batch.append(row + [parse_date(row[i]) for i in date_idx] + [n])
            if len(batch) >= 5000:
                con.executemany(f'INSERT INTO "{table}" VALUES ({placeholders})', batch)
                batch = []
        if batch:
            con.executemany(f'INSERT INTO "{table}" VALUES ({placeholders})', batch)
        loaded = con.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
        assert loaded == pf.stats["data_rows"], (table, loaded, pf.stats)
        validation["tables"][table] = {
            "source_file": fname,
            "source_columns": pf.header,
            "db_columns": cols,
            **pf.stats,
            "loaded_rows": loaded,
            "line_reconciliation": {
                "physical_lines": pf.stats["physical_lines"],
                "header_lines": 1,
                "data_lines": pf.stats["data_rows"],
                "excluded_lines": 0,
                "balances": pf.stats["physical_lines"] == 1 + loaded,
            },
        }

    # ---- validation gates ----------------------------------------------
    g = validation["gates"]
    g["line_reconciliation_balances"] = all(
        t["line_reconciliation"]["balances"] for t in validation["tables"].values()
    )
    # products grain: application type + number + product number is unique
    dup_grain = con.execute(
        "SELECT count(*) FROM (SELECT appl_type, appl_no, product_no FROM products "
        "GROUP BY ALL HAVING count(*) > 1)").fetchone()[0]
    g["products_grain_unique"] = dup_grain == 0
    # patent/exclusivity are many-per-product by design; record, don't enforce
    validation["grain"] = {
        "products": "one row per (appl_type, appl_no, product_no); verified unique",
        "patent": "many rows per product (one per listed patent/use-code pairing); NOT deduplicated",
        "exclusivity": "many rows per product (one per exclusivity code/date); source duplicate rows preserved",
    }
    validation["counts_by_appl_type"] = {
        t: dict(con.execute(f'SELECT appl_type, count(*) FROM "{t}" GROUP BY 1 ORDER BY 1').fetchall())
        for t in ("products", "patent", "exclusivity")
    }
    # leading zeros preserved
    lz = con.execute("SELECT count(*) FROM products WHERE appl_no LIKE '0%'").fetchone()[0]
    g["leading_zero_appl_no_present"] = lz > 0
    validation["leading_zero_appl_no_rows"] = lz
    # every non-sentinel date parsed
    unparsed = con.execute(
        "SELECT count(*) FROM products WHERE approval_date_parsed IS NULL "
        "AND approval_date <> '' AND approval_date <> ?", [PRE_1982_SENTINEL]).fetchone()[0]
    g["all_nonsentinel_dates_parsed"] = unparsed == 0
    validation["pre_1982_sentinel_rows"] = con.execute(
        "SELECT count(*) FROM products WHERE approval_date = ?", [PRE_1982_SENTINEL]).fetchone()[0]

    # spot checks derived from well-known approvals present in the parsed data
    spots = [
        ("LIPITOR 10mg (NDA 020702/001) approved Dec 17, 1996",
         "SELECT count(*) FROM products WHERE trade_name='LIPITOR' AND appl_no='020702' "
         "AND product_no='001' AND approval_date='Dec 17, 1996' AND appl_type='N'"),
        ("OZEMPIC (NDA 209637/001) approved Dec 5, 2017 by NOVO",
         "SELECT count(*) FROM products WHERE trade_name='OZEMPIC' AND appl_no='209637' "
         "AND product_no='001' AND approval_date='Dec 5, 2017' AND applicant='NOVO'"),
        ("NDA 209637 has listed patents",
         "SELECT CASE WHEN count(*) > 0 THEN 1 ELSE 0 END FROM patent WHERE appl_no='209637'"),
        ("NDA 209637 product 001 holds I-961 exclusivity to Jan 28, 2028",
         "SELECT count(*) FROM exclusivity WHERE appl_no='209637' AND product_no='001' "
         "AND exclusivity_code='I-961' AND exclusivity_date='Jan 28, 2028'"),
    ]
    validation["spot_checks"] = []
    for label, sql in spots:
        ok = con.execute(sql).fetchone()[0] == 1
        validation["spot_checks"].append({"check": label, "passed": ok})
    g["spot_checks_pass"] = all(s["passed"] for s in validation["spot_checks"])

    # duplicate-preservation metric (the old audit's metric, measured fresh)
    validation["duplicate_preservation"] = {
        t: {k: validation["tables"][t][k] for k in
            ("duplicate_row_groups", "duplicate_excess_rows", "duplicate_multiplicities")}
        for t in ("products", "patent", "exclusivity")
    }
    g["duplicates_measured_and_preserved"] = True

    # ---- dictionary tables ---------------------------------------------
    from datapond_build.metadata import build_columns_table, ensure_metadata, export_dictionary, user_tables

    descriptions = {
        "products": "Approved drug products (Orange Book products.txt); one row per application x product number",
        "patent": "Patents listed for approved products (patent.txt); many rows per product, not deduplicated",
        "exclusivity": "Marketing exclusivity records (exclusivity.txt); many rows per product, source duplicates preserved",
    }
    join_hints = {
        "appl_no": "products.appl_no (with appl_type, product_no)",
        "product_no": "products.product_no (with appl_type, appl_no)",
        "appl_type": "products.appl_type",
    }
    tables = user_tables(con)
    ensure_metadata(con, descriptions=descriptions, tables=tables,
                    source_url=SOURCE_PAGE, license="United States government work (public domain)",
                    replace=True)
    build_columns_table(con, join_hints=join_hints, tables=tables, quiet=True)
    export_dictionary(con, ROOT / "DICTIONARY.md",
                      title="FDA Orange Book Data Dictionary",
                      intro=[
                          f"FDA Orange Book bulk data files, {edition or 'current'} edition "
                          f"(EOBZIP_{edition}.zip, retrieved {receipt['retrieved_at_utc'][:10]}).",
                          "All source columns are preserved as TEXT exactly as published "
                          "(leading zeros intact; '~'-delimited source). `*_parsed` DATE columns "
                          f"are added for the 'Mon D, YYYY' dates and are NULL for blanks and the "
                          f"sentinel '{PRE_1982_SENTINEL}'. `source_line` is the row's physical "
                          "line number in its source file (header = line 1). Exact-duplicate "
                          "source rows are preserved, never deduplicated.",
                      ],
                      tables=tables, style="registry")
    con.execute("CHECKPOINT")
    con.close()

    validation["database"] = {
        "path": db_path.name,
        "bytes": db_path.stat().st_size,
        "sha256": sha256_file(db_path),
    }
    failed = [k for k, v in g.items() if v is not True]
    validation["status"] = "passed" if not failed else f"FAILED: {failed}"
    (evidence_dir / "validation.json").write_text(json.dumps(validation, indent=2) + "\n")
    if failed:
        raise SystemExit(f"validation gates failed: {failed}")
    return validation


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--zip", type=Path, default=ROOT / "data" / "EOBZIP.zip")
    ap.add_argument("--db", type=Path, default=ROOT / "fda-orangebook.duckdb")
    ap.add_argument("--evidence", type=Path, default=ROOT / "evidence")
    a = ap.parse_args(argv)
    a.zip.parent.mkdir(parents=True, exist_ok=True)
    v = build(a.zip, a.db, a.evidence)
    print(json.dumps({"status": v["status"], "edition": v["edition_label"],
                      "rows": {t: d["loaded_rows"] for t, d in v["tables"].items()},
                      "database": v["database"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
