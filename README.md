# pipekit

A small CLI data pipeline runner. A pipeline is a YAML file with a **source**, a list of
**transform steps** and a **sink**. pipekit reads the rows, runs each step, logs how many
rows went in and out of every step, and writes a run summary JSON.

v0.1 deliberately keeps things simple: no pandas (just the standard library `csv`, `json`
and `sqlite3`, plus pydantic, typer and PyYAML), and the whole dataset is held in memory.

## Install

Requires Python 3.11+.

```bash
git clone https://github.com/whyhang/pipekit.git
cd pipekit
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

## Quick start

```bash
pipekit validate examples/customers.yaml   # check the config only, no data is read
pipekit run examples/customers.yaml        # run it
pipekit list-steps                         # see every source, transform and sink
```

Running the example produces, in `examples/output/`:

- `customers.db`: a SQLite database with a `customers` table (5 clean rows)
- `customers_rejects.csv`: the 3 rows that failed validation, with an `_errors` column
- `customers_summary.json`: the run summary

```
12:00:00 INFO  pipeline 'customers': starting
12:00:00 INFO  [source] csv: rows_out=11
12:00:00 INFO  [1:select] rows_in=11 rows_out=11
12:00:00 INFO  [2:cast] rows_in=11 rows_out=11
12:00:00 INFO  [3:dedupe] rows_in=11 rows_out=10
12:00:00 INFO  [4:drop_nulls] rows_in=10 rows_out=9
12:00:00 INFO  [5:filter] rows_in=9 rows_out=8
12:00:00 INFO  [quality_checks] rows_in=8 rows_out=5 rejected=3
12:00:00 INFO  [sink] sqlite: rows_in=5 written=5
OK customers: read 11, wrote 5, rejected 3 in 0.01s
```

## CLI

| Command | What it does |
| --- | --- |
| `pipekit run PIPELINE.yaml [-s summary.json] [-v] [-q]` | Run a pipeline. `-s` overrides where the summary goes; `-v` debug logs, `-q` warnings only. Exits 1 on error. |
| `pipekit validate PIPELINE.yaml` | Check the YAML, step types and every step's parameters without touching data. Exits 1 if invalid, listing every problem. |
| `pipekit list-steps` | List available sources, transforms and sinks with their parameters. |
| `pipekit --version` | Print the version. |

You can also run it as `python -m pipekit ...`.

## Pipeline file

```yaml
name: customers                 # used in logs and the summary

source:
  type: csv
  path: customers.csv           # relative paths resolve against this YAML file's folder

steps:                          # run in order; each may have an optional `name`
  - type: select
    columns: [id, name, email, age]
    rename: { name: full_name }
  - type: cast
    types: { id: int, age: int }
  - type: filter
    expr: "age is None or age >= 18"
  - type: validate
    not_null: [id]
    unique: [id]
    ranges: { age: { min: 0, max: 120 } }
    rejects: output/rejects.csv

sink:
  type: sqlite
  path: output/customers.db
  table: customers

summary: output/summary.json    # default run_summary.json; null to skip
```

Unknown keys are errors, so typos are caught by `pipekit validate`.

### Sources

| Type | Parameters | Notes |
| --- | --- | --- |
| `csv` | `path`, `delimiter` (`,`), `encoding` (`utf-8`), `empty_as_null` (`true`) | Needs a header row. Every value is a string (use `cast`); empty cells become null. |
| `json` | `path`, `format` (`auto` \| `json` \| `jsonl`), `encoding` | `json` is an array of objects; `jsonl` is one object per line. `auto` picks `jsonl` for `.jsonl`/`.ndjson` files. |

### Transforms

| Type | Parameters | What it does |
| --- | --- | --- |
| `select` | `columns` (list, optional), `rename` (map, optional) | Keep only `columns`, in that order, then rename. A column that doesn't exist is an error. |
| `filter` | `expr` | Keep rows where the expression is true (see below). |
| `cast` | `types` (map of column to `int`, `float`, `str`, `bool`, `date`, `datetime`), `on_error` (`fail` \| `null`) | Convert values. Empty values become null. `bool` accepts true/false, yes/no, y/n, 1/0, t/f. Dates use ISO format. |
| `drop_nulls` | `columns` (optional) | Drop rows with a null in any listed column (or in any column if none are listed). |
| `dedupe` | `keys` (list), `keep` (`first` \| `last`) | Keep one row per distinct combination of key values. |
| `validate` | `required`, `not_null`, `unique`, `ranges`, `rejects` | Check rules; see below. |

#### Filter expressions

Python-like syntax, evaluated safely (no function calls, attribute access or imports):

- column names: `age`, or `row["unit price"]` for names with spaces; a missing column is `None`
- literals: `18`, `"NZ"`, `True`, `None`, `["NZ", "AU"]`
- operators: `== != < <= > >= in not in is is not and or not + - * / // %`

`age > 18` is simply false when `age` is null. Comparing a string with a number is an
error, so `cast` numeric columns before filtering on them.

#### Validation

```yaml
- type: validate
  required: [id, email]           # column must be present in the row
  not_null: [id]                  # value must not be null
  unique: [id, [first, last]]     # a column, or a list of columns for a composite key
  ranges:                         # inclusive numeric bounds; null values are skipped
    age: { min: 0, max: 120 }
  rejects: output/rejects.csv     # default rejects.csv; null to discard rejected rows
```

Rows that break any rule are removed and written to the rejects CSV with an `_errors`
column listing every rule they broke. For `unique`, the first valid row with a value
wins and later ones are rejected. The rejects file is rewritten on every run, so it is
empty when nothing was rejected.

### Sinks

| Type | Parameters | Notes |
| --- | --- | --- |
| `csv` | `path`, `delimiter`, `encoding` | Overwrites the file. Columns appear in first-seen order. |
| `sqlite` | `path`, `table`, `mode` (`replace` \| `append`) | `replace` drops and recreates the table. Column types are inferred (INTEGER, REAL, TEXT); dates are stored as ISO text, bools as 0/1. |

Parent folders of output files are created as needed.

## Run summary

```json
{
  "pipeline": "customers",
  "status": "success",
  "started_at": "2026-12-11T12:00:00+00:00",
  "finished_at": "2026-12-11T12:00:00+00:00",
  "seconds": 0.0123,
  "rows_read": 11,
  "rows_written": 5,
  "rows_rejected": 3,
  "steps": [
    { "name": "source", "kind": "source", "type": "csv", "rows_in": 0, "rows_out": 11, "rejected": 0, "seconds": 0.001, "rejects_file": null }
  ],
  "error": null
}
```

A failed run still writes a summary, with `"status": "failed"` and the `error` message.

## Adding a step

Steps are plugins. Subclass `Source`, `Transform` or `Sink`, declare a pydantic `Params`
model and register it:

```python
from pipekit.base import StepParams, Transform, TransformResult
from pipekit.registry import register


@register("transform", "uppercase")
class Uppercase(Transform):
    """Upper-case a text column."""

    class Params(StepParams):
        column: str

    def apply(self, rows, ctx):
        col = self.params.column
        return TransformResult([{**r, col: (r[col] or "").upper()} for r in rows])
```

Built-in steps are registered when their module is imported (see
`src/pipekit/transforms/__init__.py`). A separate package can make its steps available
by declaring an entry point in the `pipekit.plugins` group pointing at the module that
registers them:

```toml
[project.entry-points."pipekit.plugins"]
my_steps = "my_package.pipekit_steps"
```

A transform that can reject rows returns them in `TransformResult(rows, rejected)` and
overrides `rejects_path()`; the runner writes them out.

## Project layout

```
src/pipekit/
  cli.py          typer app
  config.py       pydantic models and YAML loading
  registry.py     step registry and plugin loading
  runner.py       runs a pipeline, logs counts, writes the summary
  base.py         Source / Transform / Sink base classes, RunContext
  expr.py         safe filter expression evaluator
  sources/        csv, json
  transforms/     select, filter, cast, drop_nulls, dedupe, validate
  sinks/          csv, sqlite
tests/            pytest suite, incl. an end-to-end run of the example
examples/         sample CSV and pipelines
```

## Development

```bash
pytest
```

## Not in v0.1

Incremental loads, retries, scheduling, parallelism and DAGs are out of scope for now.
