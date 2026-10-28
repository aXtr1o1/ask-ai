"""Model and thinking selection: no network and no model calls."""
import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from agent.hermes_thoughts import apply_thinking_override
from app.model_catalog import (
    Catalog, ModelSpec, SettingsError, ThinkingSpec, catalog_payload, resolve_run_settings,
)

FLASH = "google/gemini-2.5-flash"
PRO = "google/gemini-3.1-pro-preview"

CATALOG = Catalog("google", PRO, (
    ModelSpec(FLASH, "Gemini 2.5 Flash", ThinkingSpec("budget", (256, 512, 1028), 512)),
    ModelSpec(PRO, "Gemini 3.1 Pro", ThinkingSpec("level", ("low", "medium", "high"), "low")),
))


def resolve(*args, **kwargs):
    return resolve_run_settings(*args, catalog=CATALOG, **kwargs)


def test_default_model_and_thinking_when_nothing_is_given():
    run = resolve(None)
    assert (run.model, run.thinking_kind, run.thinking_value) == (PRO, "level", "low")


def test_request_choice_beats_saved_default():
    saved = {"model": PRO, "reasoning_level": "high"}
    run = resolve(FLASH, 256, None, saved)
    assert (run.model, run.thinking_value) == (FLASH, 256)


def test_saved_default_used_when_request_is_empty():
    run = resolve(None, None, None, {"model": FLASH, "reasoning_budget": 1028})
    assert (run.model, run.thinking_value) == (FLASH, 1028)


def test_saved_thinking_value_is_not_applied_to_another_model():
    run = resolve(PRO, None, None, {"model": FLASH, "reasoning_budget": 1028})
    assert (run.model, run.thinking_value) == (PRO, "low")


def test_model_without_thinking_choice_uses_that_models_default():
    assert resolve(FLASH).thinking_value == 512


def test_budget_accepts_numeric_strings_and_rejects_others():
    assert resolve(FLASH, "256").thinking_value == 256
    for bad in (300, 0, -1, 99999, "abc", 256.5, True):
        with pytest.raises(SettingsError):
            resolve(FLASH, bad)


def test_level_is_case_insensitive_and_checked():
    assert resolve(PRO, None, "HIGH").thinking_value == "high"
    with pytest.raises(SettingsError, match="Allowed values"):
        resolve(PRO, None, "extreme")


def test_wrong_kind_of_thinking_value_is_rejected():
    with pytest.raises(SettingsError, match="budget, not a thinking level"):
        resolve(FLASH, None, "high")
    with pytest.raises(SettingsError, match="level, not a reasoning budget"):
        resolve(PRO, 256, None)


def test_unknown_model_lists_the_allowed_ones():
    with pytest.raises(SettingsError) as err:
        resolve("google/gemini-9")
    assert FLASH in str(err.value) and PRO in str(err.value)


def test_resolving_does_not_change_the_saved_defaults():
    saved = {"model": PRO, "reasoning_level": "low"}
    before = dict(saved)
    resolve(FLASH, 256, None, saved)
    assert saved == before


def test_hermes_args_and_env_select_only_the_matching_kind():
    flash, pro = resolve(FLASH, 256), resolve(PRO, None, "medium")
    assert flash.hermes_args() == ["-m", FLASH, "--provider", "google"]
    assert flash.hermes_env() == {"ASKAI_THINKING_BUDGET": "256"}
    assert pro.hermes_env() == {"ASKAI_THINKING_LEVEL": "medium"}


def test_concurrent_users_keep_their_own_settings():
    before = dict(os.environ)
    jobs = [(FLASH, 256, None), (PRO, None, "high"), (FLASH, 1028, None), (PRO, None, "low")] * 25
    with ThreadPoolExecutor(16) as pool:
        runs = list(pool.map(lambda j: resolve(*j), jobs))
    for (model, budget, level), run in zip(jobs, runs):
        assert run.model == model
        assert run.thinking_value == (budget if budget else level)
    assert dict(os.environ) == before   # settings travel per run, never through shared state


def test_catalog_payload_describes_each_models_controls():
    payload = catalog_payload()
    kinds = {m["id"]: m["thinking"]["type"] for m in payload["models"]}
    assert kinds == {FLASH: "budget", PRO: "level"}
    assert payload["default_model"] in kinds


# --- the thinking config the launcher sends to Gemini -------------------------------------------

BASE = {"includeThoughts": True}


def test_gemini_25_gets_budget_only():
    assert apply_thinking_override(dict(BASE), FLASH, "high", 256) == {"includeThoughts": True, "thinkingBudget": 256}


def test_gemini_3_gets_level_only():
    assert apply_thinking_override(dict(BASE), PRO, "high", 256) == {"includeThoughts": True, "thinkingLevel": "high"}


def test_override_replaces_the_other_kind_if_hermes_set_it():
    config = {"includeThoughts": True, "thinkingLevel": "low"}
    assert apply_thinking_override(config, FLASH, None, 512) == {"includeThoughts": True, "thinkingBudget": 512}


def test_nothing_requested_leaves_config_unchanged():
    config = {"includeThoughts": True, "thinkingBudget": 1}
    assert apply_thinking_override(config, FLASH, None, None) is config
    assert apply_thinking_override(config, "gpt-5", "high", 256) is config
