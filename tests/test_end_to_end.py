import csv
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pipekit.base import PipelineError
from pipekit.cli import app
from pipekit.runner import run_file

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def example(tmp_path):
    for name in ("customers.csv", "customers.yaml", "customers_to_csv.yaml"):
        shutil.copy(EXAMPLES / name, tmp_path / name)
    return tmp_path


def test_example_pipeline_end_to_end(example):
    summary = run_file(example / "customers.yaml")
    out = example / "output"

    # 11 rows in; 1 duplicate id, 1 missing email, 1 under 18 removed;
    # validate rejects: null age (5), age 140 (8), duplicate email (9).
    assert summary.status == "success"
    assert (summary.rows_read, summary.rows_written, summary.rows_rejected) == (11, 5, 3)
    counts = [(s.name, s.rows_in, s.rows_out) for s in summary.steps]
    assert counts == [
        ("source", 0, 11),
        ("1:select", 11, 11),
        ("2:cast", 11, 11),
        ("3:dedupe", 11, 10),
        ("4:drop_nulls", 10, 9),
        ("5:filter", 9, 8),
        ("quality_checks", 8, 5),
        ("sink", 5, 5),
    ]

    conn = sqlite3.connect(out / "customers.db")
    try:
        rows = conn.execute("SELECT id, full_name, age, active FROM customers ORDER BY id").fetchall()
    finally:
        conn.close()
    assert rows == [
        (1, "Test User 01", 36, 1),
        (2, "Test User 02", 41, 1),
        (3, "Test User 03", 85, 1),
        (7, "Test User 07", 81, 0),
        (10, "Test User 10", 72, 0),
    ]

    with (out / "customers_rejects.csv").open(newline="") as f:
        rejects = {r["id"]: r["_errors"] for r in csv.DictReader(f)}
    assert rejects == {
        "5": "age is null",
        "8": "age=140 is above max 120",
        "9": "duplicate value for unique email: 'user01@example.com'",
    }

    saved = json.loads((out / "customers_summary.json").read_text())
    assert saved["status"] == "success" and saved["rows_written"] == 5
    assert saved["steps"][6]["rejects_file"].endswith("customers_rejects.csv")


def test_failed_run_still_writes_summary(tmp_path):
    (tmp_path / "in.csv").write_text("a\nx\n")
    (tmp_path / "p.yaml").write_text(
        "source: {type: csv, path: in.csv}\n"
        "steps: [{type: cast, types: {a: int}}]\n"
        "sink: {type: csv, path: out.csv}\n"
        "summary: s.json\n"
    )
    with pytest.raises(PipelineError, match="step 1:cast"):
        run_file(tmp_path / "p.yaml")
    saved = json.loads((tmp_path / "s.json").read_text())
    assert saved["status"] == "failed" and "cannot convert" in saved["error"]


runner = CliRunner()


def test_cli_run_and_summary_override(example):
    result = runner.invoke(app, ["run", str(example / "customers_to_csv.yaml"), "-s", str(example / "sum.json")])
    assert result.exit_code == 0, result.output
    assert "wrote 6" in result.output
    assert json.loads((example / "sum.json").read_text())["rows_written"] == 6
    with (example / "output" / "active_customers.csv").open(newline="") as f:
        assert next(csv.reader(f)) == ["id", "name", "country"]


def test_cli_validate(example, tmp_path):
    result = runner.invoke(app, ["validate", str(example / "customers.yaml")])
    assert result.exit_code == 0 and "valid: customers" in result.output
    bad = tmp_path / "bad.yaml"
    bad.write_text("source: {type: csv}\nsink: {type: csv, path: o.csv}\n")
    result = runner.invoke(app, ["validate", str(bad)])
    assert result.exit_code == 1
    assert "source (csv) path: Field required" in result.output


def test_cli_run_error_exit_code(tmp_path):
    (tmp_path / "p.yaml").write_text("source: {type: csv, path: missing.csv}\nsink: {type: csv, path: o.csv}\nsummary: null\n")
    result = runner.invoke(app, ["run", str(tmp_path / "p.yaml")])
    assert result.exit_code == 1 and "cannot read CSV" in result.output


def test_cli_list_steps():
    result = runner.invoke(app, ["list-steps"])
    assert result.exit_code == 0
    for name in ("csv", "json", "select", "filter", "cast", "drop_nulls", "dedupe", "validate", "sqlite"):
        assert f"  {name} " in result.output
