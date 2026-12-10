"""Plugin-style registry for sources, transforms and sinks.

Register a new step with the decorator::

    from pipekit.base import StepParams, Transform, TransformResult
    from pipekit.registry import register

    @register("transform", "uppercase")
    class Uppercase(Transform):
        class Params(StepParams):
            column: str

        def apply(self, rows, ctx):
            ...

Third-party packages can expose modules under the ``pipekit.plugins`` entry point
group; they are imported when the built-in steps load.
"""

from __future__ import annotations

import importlib
from importlib.metadata import entry_points
from typing import Callable, Literal, TypeVar

from pipekit.base import PipelineError, Sink, Source, Transform

Kind = Literal["source", "transform", "sink"]
KINDS: tuple[Kind, ...] = ("source", "transform", "sink")
_BASES = {"source": Source, "transform": Transform, "sink": Sink}

_REGISTRY: dict[str, dict[str, type]] = {kind: {} for kind in KINDS}
_loaded = False

T = TypeVar("T", bound=type)


def register(kind: Kind, name: str) -> Callable[[T], T]:
    if kind not in _REGISTRY:
        raise ValueError(f"unknown step kind {kind!r}; expected one of {KINDS}")

    def decorator(cls: T) -> T:
        if not issubclass(cls, _BASES[kind]):
            raise TypeError(f"{cls.__name__} must subclass {_BASES[kind].__name__}")
        existing = _REGISTRY[kind].get(name)
        if existing is not None and existing is not cls:
            raise ValueError(f"{kind} {name!r} is already registered by {existing.__name__}")
        cls.type_name = name
        _REGISTRY[kind][name] = cls
        return cls

    return decorator


def load_builtins() -> None:
    """Import the built-in step modules and any installed plugins (once)."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    for module in ("pipekit.sources", "pipekit.transforms", "pipekit.sinks"):
        importlib.import_module(module)
    for ep in entry_points(group="pipekit.plugins"):
        ep.load()


def get(kind: Kind, name: str) -> type:
    load_builtins()
    try:
        return _REGISTRY[kind][name]
    except KeyError:
        known = ", ".join(sorted(_REGISTRY[kind])) or "none"
        raise PipelineError(f"unknown {kind} type {name!r} (available: {known})") from None


def available(kind: Kind) -> dict[str, type]:
    load_builtins()
    return dict(sorted(_REGISTRY[kind].items()))
