"""Run a validated pipeline: source -> transforms -> sink, with per-step logging and a summary."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipekit import registry
from pipekit.base import PipelineError, RunContext
from pipekit.config import PipelineConfig, load_config
from pipekit.sinks.csv_file import write_csv

log = logging.getLogger("pipekit")


@dataclass
class StepStats:
    name: str
    kind: str
    type: str
    rows_in: int = 0
    rows_out: int = 0
    rejected: int = 0
    seconds: float = 0.0
    rejects_file: str | None = None


@dataclass
class RunSummary:
    pipeline: str
    status: str = "running"
    started_at: str = ""
    finished_at: str | None = None
    seconds: float = 0.0
    rows_read: int = 0
    rows_written: int = 0
    rows_rejected: int = 0
    steps: list[StepStats] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_file(path: str | Path, summary_path: str | Path | None = None) -> RunSummary:
    """Load a pipeline YAML file and run it. Relative paths resolve against its folder."""
    path = Path(path)
    config = load_config(path)
    return run_pipeline(config, base_dir=path.resolve().parent, summary_path=summary_path)


def run_pipeline(
    config: PipelineConfig,
    base_dir: str | Path | None = None,
    summary_path: str | Path | None = None,
) -> RunSummary:
    ctx = RunContext(Path(base_dir) if base_dir else Path.cwd())
    summary = RunSummary(pipeline=config.name, started_at=_now())
    start = time.perf_counter()
    log.info("pipeline %r: starting", config.name)
    try:
        _execute(config, ctx, summary)
        summary.status = "success"
    except Exception as exc:
        summary.status = "failed"
        summary.error = str(exc)
        log.error("pipeline %r failed: %s", config.name, exc)
        raise
    finally:
        summary.finished_at = _now()
        summary.seconds = round(time.perf_counter() - start, 4)
        target = summary_path if summary_path is not None else config.summary
        if target:
            out = ctx.resolve(target)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(summary.to_dict(), indent=2), encoding="utf-8")
            log.info("summary written to %s", out)
    log.info(
        "pipeline %r: done in %.3fs (read=%d written=%d rejected=%d)",
        config.name, summary.seconds, summary.rows_read, summary.rows_written, summary.rows_rejected,
    )
    return summary


def _execute(config: PipelineConfig, ctx: RunContext, summary: RunSummary) -> None:
    # Source
    src_cls = registry.get("source", config.source.type)
    source = src_cls(config.source.parse_params("source"))
    stats = StepStats(config.source.name or "source", "source", config.source.type)
    summary.steps.append(stats)
    t = time.perf_counter()
    rows = source.read(ctx)
    stats.rows_out = summary.rows_read = len(rows)
    stats.seconds = round(time.perf_counter() - t, 4)
    log.info("[source] %s: rows_out=%d", config.source.type, len(rows))

    # Transforms
    for i, step_cfg in enumerate(config.steps, start=1):
        cls = registry.get("transform", step_cfg.type)
        step = cls(step_cfg.parse_params("transform"))
        name = step_cfg.name or f"{i}:{step_cfg.type}"
        stats = StepStats(name, "transform", step_cfg.type, rows_in=len(rows))
        summary.steps.append(stats)
        t = time.perf_counter()
        try:
            result = step.apply(rows, ctx)
        except PipelineError as exc:
            raise PipelineError(f"step {name}: {exc}") from exc
        rows = result.rows
        stats.rows_out = len(rows)
        stats.rejected = len(result.rejected)
        summary.rows_rejected += stats.rejected
        rejects = step.rejects_path()
        if rejects:
            out = ctx.resolve(rejects)
            write_csv(out, result.rejected)
            stats.rejects_file = str(out)
        stats.seconds = round(time.perf_counter() - t, 4)
        extra = f" rejected={stats.rejected}" if stats.rejected or rejects else ""
        log.info("[%s] rows_in=%d rows_out=%d%s", name, stats.rows_in, stats.rows_out, extra)

    # Sink
    sink_cls = registry.get("sink", config.sink.type)
    sink = sink_cls(config.sink.parse_params("sink"))
    stats = StepStats(config.sink.name or "sink", "sink", config.sink.type, rows_in=len(rows))
    summary.steps.append(stats)
    t = time.perf_counter()
    written = sink.write(rows, ctx)
    stats.rows_out = summary.rows_written = written
    stats.seconds = round(time.perf_counter() - t, 4)
    log.info("[sink] %s: rows_in=%d written=%d", config.sink.type, len(rows), written)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
