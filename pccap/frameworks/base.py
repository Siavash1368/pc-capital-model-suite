"""Common result type and parameter access for the framework calculators."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

FRAMEWORK_DIR = Path(__file__).resolve().parents[2] / "config" / "frameworks"


@dataclass
class CapitalResult:
    framework: str
    required: float                      # required capital (ECR for the BSCR)
    available: float
    by_module: dict[str, float]          # stand-alone charges, before diversification
    detail: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    params_used: dict[str, str] = field(default_factory=dict)   # parameter path -> status

    @property
    def ratio(self) -> float:
        return self.available / self.required if self.required > 0 else float("nan")

    @property
    def undiversified(self) -> float:
        return float(sum(self.by_module.values()))

    @property
    def unverified_params(self) -> list[str]:
        return sorted(k for k, s in self.params_used.items() if s != "verified")


@lru_cache(maxsize=None)
def load_params(name: str) -> dict:
    with open(FRAMEWORK_DIR / f"{name}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


class Params:
    """Reads {value, source, status} leaves and records which ones were used."""

    def __init__(self, name: str, tree: dict | None = None):
        self.name = name
        self.tree = tree if tree is not None else load_params(name)
        self.used: dict[str, str] = {}

    def get(self, *path):
        node = self.tree
        for p in path:
            node = node[p]
        if not (isinstance(node, dict) and "value" in node and "status" in node):
            raise KeyError(f"{'.'.join(map(str, path))} is not a parameter leaf")
        if node["value"] is None:
            raise ValueError(f"parameter {'.'.join(map(str, path))} has no value")
        self.used[".".join(map(str, path))] = node["status"]
        return node["value"]


def audit(name: str) -> list[dict]:
    """List every parameter leaf of a framework file with source and status."""
    rows: list[dict] = []

    def walk(node, path):
        if isinstance(node, dict) and "value" in node and "status" in node:
            rows.append({"framework": name, "parameter": ".".join(path),
                         "status": node["status"], "source": node.get("source", ""),
                         "has_value": node["value"] is not None})
        elif isinstance(node, dict):
            for k, v in node.items():
                walk(v, path + [str(k)])

    walk(load_params(name), [])
    return rows
