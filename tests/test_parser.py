"""Unit tests for the Orange Book file parser in build.py.

All fixtures here are SYNTHETIC: tiny hand-written files in the Orange Book
format (tilde-delimited, CRLF, ASCII). They are not FDA data and the values
are invented for testing only.
"""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import PRE_1982_SENTINEL, norm_col, parse_date, parse_orange_book_file


def write(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / name
    p.write_bytes(text.encode("ascii"))
    return p


HEADER = "Appl_Type~Appl_No~Product_No~Exclusivity_Code~Exclusivity_Date"


def test_basic_parse_preserves_rows_and_leading_zeros(tmp_path):
    p = write(tmp_path, "synthetic.txt",
              HEADER + "\r\n"
              "N~001234~001~TEST~Jan 2, 2030\r\n"
              "A~099999~002~TEST~Feb 28, 2031\r\n")
    pf = parse_orange_book_file(p)
    assert pf.header == HEADER.split("~")
    assert pf.stats["data_rows"] == 2
    assert pf.stats["excluded_lines"] == 0
    assert pf.rows[0][1] == "001234"  # leading zeros intact, as text
    assert pf.crlf_terminated_final_line is True


def test_unterminated_final_line_counted(tmp_path):
    # Real Orange Book files end without a trailing CRLF; both forms must count the same.
    p = write(tmp_path, "synthetic.txt", HEADER + "\r\nN~001234~001~TEST~Jan 2, 2030")
    pf = parse_orange_book_file(p)
    assert pf.stats["data_rows"] == 1
    assert pf.physical_lines == 2
    assert pf.crlf_terminated_final_line is False


def test_exact_duplicate_rows_preserved_and_measured(tmp_path):
    row = "N~001234~001~TEST~Jan 2, 2030"
    p = write(tmp_path, "synthetic.txt",
              HEADER + "\r\n" + row + "\r\n" + row + "\r\n" + row + "\r\n"
              "A~005678~001~TEST~Feb 2, 2030\r\n")
    pf = parse_orange_book_file(p)
    assert pf.stats["data_rows"] == 4  # duplicates kept, never collapsed
    assert pf.stats["duplicate_row_groups"] == 1
    assert pf.stats["duplicate_excess_rows"] == 2
    assert pf.stats["duplicate_multiplicities"] == {3: 1}


def test_field_count_mismatch_fails_hard(tmp_path):
    p = write(tmp_path, "synthetic.txt", HEADER + "\r\nN~001234~001~TEST\r\n")
    with pytest.raises(ValueError, match="expected 5"):
        parse_orange_book_file(p)


def test_blank_interior_line_fails_hard(tmp_path):
    p = write(tmp_path, "synthetic.txt",
              HEADER + "\r\n\r\nN~001234~001~TEST~Jan 2, 2030\r\n")
    with pytest.raises(ValueError, match="blank data line"):
        parse_orange_book_file(p)


def test_bare_lf_fails_hard(tmp_path):
    p = write(tmp_path, "synthetic.txt", HEADER + "\nN~001234~001~TEST~Jan 2, 2030\n")
    with pytest.raises(ValueError, match="bare LF"):
        parse_orange_book_file(p)


def test_non_ascii_fails_hard(tmp_path):
    p = tmp_path / "synthetic.txt"
    p.write_bytes((HEADER + "\r\nN~001234~001~T\xe9ST~Jan 2, 2030\r\n").encode("latin-1"))
    with pytest.raises(UnicodeDecodeError):
        parse_orange_book_file(p)


def test_date_semantics():
    assert parse_date("Dec 17, 1996") == dt.date(1996, 12, 17)
    assert parse_date("Jan 2, 2030") == dt.date(2030, 1, 2)
    assert parse_date("") is None
    assert parse_date(PRE_1982_SENTINEL) is None
    with pytest.raises(ValueError):
        parse_date("17 Dec 1996")


def test_norm_col():
    assert norm_col("DF;Route") == "df_route"
    assert norm_col("Appl_No") == "appl_no"
    assert norm_col("Patent_Expire_Date_Text") == "patent_expire_date_text"
