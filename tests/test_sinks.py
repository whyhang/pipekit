import csv
import sqlite3
from datetime import date

from pipekit.sinks.csv_file import CsvSink
from pipekit.sinks.sqlite import SqliteSink

ROWS = [{"id": 1, "name": "a", "score": 1.5, "ok": True, "d": date(2024, 1, 2)}, {"id": 2, "name": None, "extra": "x"}]


def test_csv_sink_writes_union_of_columns(ctx, tmp_path):
    n = CsvSink(CsvSink.Params(path="out/data.csv")).write(ROWS, ctx)
    assert n == 2
    with (tmp_path / "out" / "data.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == ["id", "name", "score", "ok", "d", "extra"]
    assert rows[0]["ok"] == "true" and rows[0]["d"] == "2024-01-02"
    assert rows[1]["name"] == "" and rows[1]["extra"] == "x"


def test_sqlite_sink_replace_and_types(ctx, tmp_path):
    sink = SqliteSink(SqliteSink.Params(path="db.sqlite", table="my table"))
    assert sink.write(ROWS, ctx) == 2
    assert sink.write(ROWS, ctx) == 2  # replace: still 2 rows
    conn = sqlite3.connect(tmp_path / "db.sqlite")
    try:
        assert conn.execute('SELECT COUNT(*) FROM "my table"').fetchone() == (2,)
        cols = {r[1]: r[2] for r in conn.execute('PRAGMA table_info("my table")')}
        assert cols == {"id": "INTEGER", "name": "TEXT", "score": "REAL", "ok": "INTEGER", "d": "TEXT", "extra": "TEXT"}
        assert conn.execute('SELECT d, ok FROM "my table" WHERE id = 1').fetchone() == ("2024-01-02", 1)
    finally:
        conn.close()


def test_sqlite_sink_append(ctx, tmp_path):
    rows = [{"id": 1}]
    SqliteSink(SqliteSink.Params(path="db.sqlite", table="t")).write(rows, ctx)
    SqliteSink(SqliteSink.Params(path="db.sqlite", table="t", mode="append")).write(rows, ctx)
    conn = sqlite3.connect(tmp_path / "db.sqlite")
    try:
        assert conn.execute("SELECT COUNT(*) FROM t").fetchone() == (2,)
    finally:
        conn.close()


def test_sqlite_sink_no_rows(ctx):
    assert SqliteSink(SqliteSink.Params(path="db.sqlite", table="t")).write([], ctx) == 0
