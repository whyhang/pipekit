"""Command line interface: ``pipekit run``, ``pipekit validate`` and ``pipekit list-steps``."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import typer

from pipekit import __version__, registry
from pipekit.base import PipelineError
from pipekit.config import load_config
from pipekit.runner import run_file

app = typer.Typer(help="pipekit: run small data pipelines defined in YAML.", no_args_is_help=True)

PipelineArg = typer.Argument(..., exists=True, dir_okay=False, help="Pipeline YAML file.")


def _version(value: bool) -> None:
    if value:
        typer.echo(f"pipekit {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(False, "--version", callback=_version, is_eager=True, help="Show version."),
) -> None:
    """pipekit: run small data pipelines defined in YAML."""


@app.command()
def run(
    pipeline: Path = PipelineArg,
    summary: Optional[Path] = typer.Option(
        None, "--summary", "-s", help="Write the run summary JSON here (overrides the YAML)."
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show debug logging."),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Only log warnings and errors."),
) -> None:
    """Run a pipeline."""
    level = logging.DEBUG if verbose else logging.WARNING if quiet else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)-5s %(message)s", datefmt="%H:%M:%S")
    try:
        result = run_file(pipeline, summary_path=summary.resolve() if summary else None)
    except PipelineError as exc:
        typer.secho(f"error: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    typer.secho(
        f"OK {result.pipeline}: read {result.rows_read}, wrote {result.rows_written}, "
        f"rejected {result.rows_rejected} in {result.seconds:.2f}s",
        fg=typer.colors.GREEN,
    )


@app.command()
def validate(pipeline: Path = PipelineArg) -> None:
    """Check a pipeline file's configuration without reading any data."""
    try:
        config = load_config(pipeline)
    except PipelineError as exc:
        typer.secho(f"invalid: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(1) from None
    chain = " -> ".join([config.source.type, *(s.type for s in config.steps), config.sink.type])
    typer.secho(f"valid: {config.name} ({chain})", fg=typer.colors.GREEN)


@app.command("list-steps")
def list_steps() -> None:
    """List the available sources, transforms and sinks with their parameters."""
    for kind in registry.KINDS:
        typer.secho(f"{kind}s:", bold=True)
        for name, cls in registry.available(kind).items():
            doc = (cls.__doc__ or "").strip().splitlines()
            typer.echo(f"  {name:<11} {doc[0] if doc else ''}")
            for field_name, info in cls.Params.model_fields.items():
                default = "required" if info.is_required() else f"default {info.default!r}"
                typer.echo(f"      {field_name}: {_type_name(info.annotation)} ({default})")
        typer.echo()


def _type_name(annotation: object) -> str:
    text = getattr(annotation, "__name__", None) if not getattr(annotation, "__args__", None) else None
    return text or str(annotation).replace("typing.", "").replace("pipekit.transforms.validate.", "")


if __name__ == "__main__":  # pragma: no cover
    app()
