import pytest

from pipekit import registry
from pipekit.base import PipelineError, StepParams, Transform, TransformResult
from pipekit.config import load_config


def test_builtins_registered():
    assert set(registry.available("source")) == {"csv", "json"}
    assert set(registry.available("transform")) == {"select", "filter", "cast", "drop_nulls", "dedupe", "validate"}
    assert set(registry.available("sink")) == {"csv", "sqlite"}


def test_register_custom_transform():
    @registry.register("transform", "test_upper")
    class Upper(Transform):
        class Params(StepParams):
            column: str

        def apply(self, rows, ctx):
            return TransformResult([{**r, self.params.column: r[self.params.column].upper()} for r in rows])

    cls = registry.get("transform", "test_upper")
    assert cls.type_name == "test_upper"
    assert cls(cls.Params(column="a")).apply([{"a": "x"}], None).rows == [{"a": "X"}]


def test_register_checks_base_class():
    with pytest.raises(TypeError):
        registry.register("sink", "bad")(object)


def test_unknown_type_lists_available():
    with pytest.raises(PipelineError, match="available: csv, json"):
        registry.get("source", "parquet")


def write(tmp_path, text):
    p = tmp_path / "p.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_load_valid_config(tmp_path):
    cfg = load_config(write(tmp_path, """
name: t
source: {type: csv, path: in.csv}
steps:
  - {type: dedupe, keys: [id], name: dd}
sink: {type: csv, path: out.csv}
"""))
    assert cfg.name == "t" and cfg.steps[0].name == "dd" and cfg.steps[0].raw_params == {"keys": ["id"]}


def test_config_errors_are_collected(tmp_path):
    p = write(tmp_path, """
source: {type: csvv, path: in.csv}
steps:
  - {type: dedupe}
  - {type: filter, expr: "import os"}
  - {type: cast, types: {a: int}, typo: 1}
sink: {type: sqlite, path: x.db}
""")
    with pytest.raises(PipelineError) as info:
        load_config(p)
    msg = str(info.value)
    assert "unknown source type 'csvv'" in msg
    assert "steps[0] (dedupe) keys: Field required" in msg
    assert "steps[1]: invalid expression" in msg
    assert "steps[2] (cast) typo: Extra inputs are not permitted" in msg
    assert "sink (sqlite) table: Field required" in msg


def test_config_bad_yaml_and_top_level(tmp_path):
    with pytest.raises(PipelineError, match="invalid YAML"):
        load_config(write(tmp_path, "source: [unclosed"))
    with pytest.raises(PipelineError, match="mapping"):
        load_config(write(tmp_path, "- a\n- b\n"))
    with pytest.raises(PipelineError, match="sink: Field required"):
        load_config(write(tmp_path, "source: {type: csv, path: a.csv}\n"))
