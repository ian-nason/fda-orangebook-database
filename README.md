# FDA Orange Book (approved drug products, patents, exclusivity)

Builder for the datapond `fda-orangebook` database: the three bulk data files
behind FDA's *Approved Drug Products with Therapeutic Equivalence Evaluations*
(the Orange Book), loaded losslessly into a single DuckDB file.

**Edition: 2026_11** (`EOBZIP_2026_11.zip`, FDA Last-Modified 2026-12-11,
retrieved 2026-12-20). 49,166 products, 22,833 patent records, 2,480
exclusivity records.

| Table | Source file | Rows | Grain |
|---|---|---:|---|
| `products` | products.txt | 49,166 | one row per application x product number (verified unique) |
| `patent` | patent.txt | 22,833 | many per product (patent x use code); not deduplicated |
| `exclusivity` | exclusivity.txt | 2,480 | many per product; exact source duplicates preserved |

## Provenance (read this)

This is a **new, fresh-implementation build of the current official edition**,
selected explicitly from the FDA [Orange Book Data Files
page](https://www.fda.gov/drugs/drug-approvals-and-databases/orange-book-data-files).
A historical private bulk build labeled `2026_10` (content modified 2026-11-13;
48,990 products / 22,599 patents / 2,462 exclusivities) previously existed, but
its exact source ZIP (1,104,034 bytes, sha256 `d4dbc9d8…7792241`) was discarded
without an immutable locator and its builder code is unrecoverable. This build
does **not** reproduce it. The current ZIP is a different, newer edition
(1,110,221 bytes, sha256 `6fcd9fda…f920da`); both identities are recorded in
[`evidence/source-receipt.json`](evidence/source-receipt.json). Against those
historical anchors this edition adds +176 products, +234 patent rows and +18
exclusivity rows — ordinary month-over-month Orange Book growth, not a
discrepancy.

## Preservation rules

- Every source data row is loaded exactly once, byte-for-byte. Exact-duplicate
  rows in the source are **kept and measured**, never deduplicated: this
  edition has 54 duplicated row-values in `exclusivity` carrying 74 excess
  copies (34 rows appear twice, 20 appear three times); `products` and
  `patent` have none. (The old 2026-10 audit also recorded 74 excess
  duplicate rows.)
- Identifiers (`appl_no`, `product_no`, `patent_no`) stay TEXT; leading zeros
  survive (e.g. `appl_no = '020702'`).
- Source date text (`Mon D, YYYY`) is preserved verbatim; `*_parsed` DATE
  companion columns are NULL only for blanks and the documented sentinel
  `Approved Prior to Jan 1, 1982` (5,873 products).
- `source_line` records each row's physical line number in its source file, so
  source order and duplicate copies remain addressable.
- Column names are lower-snake-cased from the source headers (`DF;Route` →
  `df_route`); the original headers are recorded in `evidence/validation.json`.

## Build

```bash
uv run python build.py            # downloads the ZIP if data/EOBZIP.zip is absent
uv run python -m pytest tests/    # parser unit tests (synthetic fixtures)
```

The build runs single-threaded with a 256 MiB DuckDB memory limit, hard-fails
on any parse irregularity (field-count mismatch, blank line, non-ASCII), and
exits non-zero unless every validation gate in `evidence/validation.json`
passes (line-count reconciliation, unique products grain, date parsing,
duplicate measurement, and spot checks such as LIPITOR NDA 020702/001 approved
Dec 17, 1996 and OZEMPIC NDA 209637/001 approved Dec 5, 2017).

## Licensing

The Orange Book data files are a United States government work in the public
domain: per [FDA's website policies](https://www.fda.gov/about-fda/about-website/website-policies),
"the contents of the FDA website … are not copyrighted. They are in the public
domain." That page also carries FDA's website disclaimer. The Orange Book is
published for its statutory purpose; therapeutic-equivalence codes and patent
or exclusivity listings should be interpreted with the Orange Book preface.
The source ZIP and database are not committed to git; evidence receipts are.

## Published database

Hugging Face: [Nason/fda-orangebook-database](https://huggingface.co/datasets/Nason/fda-orangebook-database)

```python
import datapond
con = datapond.connect('fda-orangebook')
try:
    con.execute("SET threads=1; SET memory_limit='128MiB'; SET max_temp_directory_size='0B'")
    print(con.execute("SELECT trade_name, applicant, approval_date FROM products "
                      "WHERE appl_no='020702' ORDER BY product_no").fetchall())
finally:
    con.close()
```
