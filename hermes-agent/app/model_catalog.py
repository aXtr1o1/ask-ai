"""Which models a request may use, and which thinking setting each one accepts.

Read from config/agent.yaml (`agent.models`), so adding a model is a config change. This module has
no database or Hermes dependency: it turns "what was asked" plus "what the user saved" into the
exact settings for one run, or raises SettingsError with a message that is safe to show the user.

Gemini 2.5 models take a numeric thinking budget; Gemini 3 models take a thinking level. Only the
kind that matches the model is accepted (the API rejects the wrong kind).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "agent.yaml"


class SettingsError(ValueError):
    """A model or thinking value that is not allowed. The message is meant for the user."""


@dataclass(frozen=True)
class ThinkingSpec:
    kind: str                    # "budget" or "level"
    allowed: tuple
    default: Any


@dataclass(frozen=True)
class ModelSpec:
    id: str
    label: str
    thinking: ThinkingSpec


@dataclass(frozen=True)
class Catalog:
    provider: str
    default_model: str
    models: tuple[ModelSpec, ...]

    def get(self, model_id: str) -> ModelSpec | None:
        return next((m for m in self.models if m.id == model_id), None)


@dataclass(frozen=True)
class RunSettings:
    """Everything one Hermes run needs; built per request and never shared."""
    model: str
    provider: str
    thinking_kind: str           # "budget" or "level"
    thinking_value: Any          # int for a budget, str for a level

    def hermes_args(self) -> list[str]:
        """Command-line flags that select the model for this run only (the profile is untouched)."""
        return ["-m", self.model, "--provider", self.provider]

    def hermes_env(self) -> dict[str, str]:
        """Environment variables for this run's process, read by agent/hermes_thoughts.py."""
        key = "ASKAI_THINKING_BUDGET" if self.thinking_kind == "budget" else "ASKAI_THINKING_LEVEL"
        return {key: str(self.thinking_value)}


_cache_lock = threading.Lock()
_cache: tuple[float, Catalog] | None = None


def _parse_catalog(document: dict) -> Catalog:
    agent = (document or {}).get("agent") or {}
    section = agent.get("models") or {}
    default = agent.get("model") or {}
    provider = str(default.get("provider") or "google")   # one provider setting: agent.model.provider
    default_model = str(default.get("name") or "")
    models = []
    for entry in section.get("available") or []:
        thinking = entry.get("thinking") or {}
        kind = str(thinking.get("type") or "")
        if kind not in ("budget", "level"):
            raise ValueError(f"agent.models: thinking.type for {entry.get('id')} must be 'budget' or 'level'")
        allowed = tuple(thinking.get("allowed") or ())
        if not allowed or thinking.get("default") not in allowed:
            raise ValueError(f"agent.models: default thinking value for {entry.get('id')} must be one of its allowed values")
        models.append(ModelSpec(str(entry["id"]), str(entry.get("label") or entry["id"]),
                                ThinkingSpec(kind, allowed, thinking["default"])))
    if not models:
        raise ValueError("agent.models.available is empty in config/agent.yaml")
    if default_model not in [m.id for m in models]:
        raise ValueError(f"agent.model.name ({default_model}) must be listed in agent.models.available")
    return Catalog(provider, default_model, tuple(models))


def load_catalog() -> Catalog:
    """The catalog, re-read automatically when config/agent.yaml changes (no restart needed)."""
    global _cache
    mtime = _CONFIG_PATH.stat().st_mtime
    with _cache_lock:
        if _cache is None or _cache[0] != mtime:
            _cache = (mtime, _parse_catalog(yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8"))))
        return _cache[1]


def catalog_payload() -> dict:
    """The catalog in the shape the frontend needs to draw its controls."""
    catalog = load_catalog()
    return {
        "default_model": catalog.default_model,
        "models": [{
            "id": m.id,
            "label": m.label,
            "thinking": {"type": m.thinking.kind, "allowed": list(m.thinking.allowed), "default": m.thinking.default},
        } for m in catalog.models],
    }


def _clean_budget(value: Any) -> int:
    if isinstance(value, bool) or value in (None, ""):
        raise SettingsError("The reasoning budget must be a whole number.")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise SettingsError(f"The reasoning budget must be a whole number, not {value!r}.") from None
    if number != int(number):
        raise SettingsError("The reasoning budget must be a whole number.")
    return int(number)


def resolve_run_settings(
    model: str | None,
    reasoning_budget: Any = None,
    reasoning_level: Any = None,
    saved: dict | None = None,
    catalog: Catalog | None = None,
) -> RunSettings:
    """Settings for one run: the request's values, else the user's saved ones, else the defaults.

    `saved` is the user's stored preference ({"model", "reasoning_budget", "reasoning_level"}) or None.
    Nothing here writes anything: a request override never changes what the user has saved. A saved
    thinking value is used only with the model it was saved for.
    """
    catalog = catalog or load_catalog()
    saved = saved or {}
    model_id = (model or "").strip() or saved.get("model") or catalog.default_model
    spec = catalog.get(model_id)
    if spec is None:
        allowed = ", ".join(m.id for m in catalog.models)
        raise SettingsError(f"Unsupported model '{model_id}'. Allowed models: {allowed}.")

    thinking = spec.thinking
    asked_budget = reasoning_budget not in (None, "")
    asked_level = reasoning_level not in (None, "")
    if thinking.kind == "budget":
        if asked_level:
            raise SettingsError(f"{spec.label} uses a reasoning budget, not a thinking level.")
        if asked_budget:
            value = _clean_budget(reasoning_budget)
            if value not in thinking.allowed:
                raise SettingsError(f"Unsupported reasoning budget {value} for {spec.label}. "
                                    f"Allowed values: {', '.join(map(str, thinking.allowed))}.")
        elif saved.get("model") == spec.id and saved.get("reasoning_budget") in thinking.allowed:
            value = saved["reasoning_budget"]
        else:
            value = thinking.default
    else:
        if asked_budget:
            raise SettingsError(f"{spec.label} uses a thinking level, not a reasoning budget.")
        if asked_level:
            value = str(reasoning_level).strip().lower()
            if value not in thinking.allowed:
                raise SettingsError(f"Unsupported thinking level '{reasoning_level}' for {spec.label}. "
                                    f"Allowed values: {', '.join(thinking.allowed)}.")
        elif saved.get("model") == spec.id and saved.get("reasoning_level") in thinking.allowed:
            value = saved["reasoning_level"]
        else:
            value = thinking.default
    return RunSettings(spec.id, catalog.provider, thinking.kind, value)
