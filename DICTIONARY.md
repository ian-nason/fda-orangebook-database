# FDA Orange Book Data Dictionary

FDA Orange Book bulk data files, 2026_11 edition (EOBZIP_2026_11.zip, retrieved 2026-12-20).
All source columns are preserved as TEXT exactly as published (leading zeros intact; '~'-delimited source). `*_parsed` DATE columns are added for the 'Mon D, YYYY' dates and are NULL for blanks and the sentinel 'Approved Prior to Jan 1, 1982'. `source_line` is the row's physical line number in its source file (header = line 1). Exact-duplicate source rows are preserved, never deduplicated.

## exclusivity

Marketing exclusivity records (exclusivity.txt); many rows per product, source duplicates preserved

Rows: 2,480

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| appl_type | VARCHAR | 0.0% | A | products.appl_type |
| appl_no | VARCHAR | 0.0% | 017031 | products.appl_no (with appl_type, product_no) |
| product_no | VARCHAR | 0.0% | 001 | products.product_no (with appl_type, appl_no) |
| exclusivity_code | VARCHAR | 0.0% | CGT |  |
| exclusivity_date | VARCHAR | 0.0% | Apr 1, 2031 |  |
| exclusivity_date_parsed | DATE | 0.0% | 2022-03-06 |  |
| source_line | INTEGER | 0.0% | 10 |  |

## patent

Patents listed for approved products (patent.txt); many rows per product, not deduplicated

Rows: 22,833

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| appl_type | VARCHAR | 0.0% | N | products.appl_type |
| appl_no | VARCHAR | 0.0% | 008372 | products.appl_no (with appl_type, product_no) |
| product_no | VARCHAR | 0.0% | 001 | products.product_no (with appl_type, appl_no) |
| patent_no | VARCHAR | 0.0% | 10000480 |  |
| patent_expire_date_text | VARCHAR | 0.0% | Apr 1, 2026 |  |
| drug_substance_flag | VARCHAR | 0.0% |  |  |
| drug_product_flag | VARCHAR | 0.0% |  |  |
| patent_use_code | VARCHAR | 0.0% |  |  |
| delist_flag | VARCHAR | 0.0% |  |  |
| submission_date | VARCHAR | 0.0% |  |  |
| patent_expire_date_text_parsed | DATE | 0.0% | 2025-07-13 |  |
| submission_date_parsed | DATE | 12.4% | 2010-09-29 |  |
| source_line | INTEGER | 0.0% | 10 |  |

## products

Approved drug products (Orange Book products.txt); one row per application x product number

Rows: 49,166

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| ingredient | VARCHAR | 0.0% | ABACAVIR SULFATE |  |
| df_route | VARCHAR | 0.0% | AEROSOL, FOAM;RECTAL |  |
| trade_name | VARCHAR | 0.0% | "CLOPRA-""YELLOW""" |  |
| applicant | VARCHAR | 0.0% | 3D IMAGING DRUG |  |
| strength | VARCHAR | 0.0% | 0.00083MG/SPRAY |  |
| appl_type | VARCHAR | 0.0% | A | products.appl_type |
| appl_no | VARCHAR | 0.0% | 000004 | products.appl_no (with appl_type, product_no) |
| product_no | VARCHAR | 0.0% | 001 | products.product_no (with appl_type, appl_no) |
| te_code | VARCHAR | 0.0% |  |  |
| approval_date | VARCHAR | 0.0% | Approved Prior to Jan 1, 1982 |  |
| rld | VARCHAR | 0.0% | No |  |
| rs | VARCHAR | 0.0% | No |  |
| type | VARCHAR | 0.0% | DISCN |  |
| applicant_full_name | VARCHAR | 0.0% | 3D IMAGING DRUG DESIGN AND DEVELOPMENT LLC |  |
| approval_date_parsed | DATE | 11.9% | 1982-01-04 |  |
| source_line | INTEGER | 0.0% | 10 |  |
