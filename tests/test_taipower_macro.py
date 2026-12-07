"""Unit tests for taipower.jinja macros and repository YAML/JSON manifests.

Runs directly against the root `taipower.jinja` using Jinja2 with minimal shims
matching Home Assistant's `strptime`, `timedelta`, and `as_function` filter.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import jinja2
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


def _as_function(macro: Any):
    """Minimal equivalent of Home Assistant's `as_function` filter."""

    def _wrapper(*args: Any, **kwargs: Any) -> Any:
        box: list[Any] = []

        def _returns(value: Any) -> str:
            box.append(value)
            return ""

        macro(*args, returns=_returns, **kwargs)
        return box[0] if box else None

    return _wrapper


@pytest.fixture(scope="module")
def env() -> jinja2.Environment:
    e = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(REPO_ROOT)),
        extensions=["jinja2.ext.do"],
        undefined=jinja2.StrictUndefined,
    )
    e.globals["strptime"] = dt.datetime.strptime
    e.globals["timedelta"] = dt.timedelta
    e.filters["as_function"] = _as_function
    return e


def calc_bill(env: jinja2.Environment, *args: Any, **kwargs: Any) -> dict[str, Any]:
    mod = env.get_template("taipower.jinja").module
    fn = _as_function(mod.macro_taipower_bill)
    return fn(*args, **kwargs)


def next_read(env: jinja2.Environment, *args: Any, **kwargs: Any) -> str:
    mod = env.get_template("taipower.jinja").module
    fn = _as_function(mod.macro_taipower_next_read)
    return fn(*args, **kwargs)


class TestTariffTiersAndBoundaries:
    """Verify official 2025-10-01 residential non-TOU progressive tiers."""

    @pytest.mark.parametrize(
        ("kwh", "expected_cost", "expected_rate", "expected_tier", "expected_next"),
        [
            (0, 0.00, 1.78, 1, 240.0),
            (100, 178.00, 1.78, 1, 140.0),
            # Exact tier boundaries must switch to next tier's right-hand marginal rate
            (240, 427.20, 2.26, 2, 420.0),
            (660, 1376.40, 3.13, 3, 340.0),
            (1000, 2440.60, 4.24, 4, 400.0),
            (1400, 4136.60, 5.27, 5, 600.0),
            (2000, 7298.60, 7.03, 6, None),
            (2500, 10813.60, 7.03, 6, None),
        ],
    )
    def test_non_summer_tiers(
        self,
        env: jinja2.Environment,
        kwh: float,
        expected_cost: float,
        expected_rate: float,
        expected_tier: int,
        expected_next: float | None,
    ) -> None:
        r = calc_bill(env, kwh, "2026-10-27", "2026-12-23")
        assert r["cost"] == expected_cost
        assert r["rate"] == expected_rate
        assert r["tier"] == expected_tier
        assert r["next_tier_kwh"] == expected_next
        assert r["summer_days"] == 0
        assert r["non_summer_days"] == 57
        assert r["tariff_version"] == "2025-10-01"

    @pytest.mark.parametrize(
        ("kwh", "expected_cost", "expected_rate", "expected_tier"),
        [
            (240, 427.20, 2.55, 2),
            (461, 990.75, 2.55, 2),
            (660, 1498.20, 3.80, 3),
            (1000, 2790.20, 5.14, 4),
            (1400, 4846.20, 6.44, 5),
            (2000, 8710.20, 8.86, 6),
            (2500, 13140.20, 8.86, 6),
        ],
    )
    def test_summer_tiers(
        self,
        env: jinja2.Environment,
        kwh: float,
        expected_cost: float,
        expected_rate: float,
        expected_tier: int,
    ) -> None:
        r = calc_bill(env, kwh, "2026-06-25", "2026-08-26")
        assert r["cost"] == expected_cost
        assert r["rate"] == expected_rate
        assert r["tier"] == expected_tier
        assert r["summer_days"] == 62
        assert r["non_summer_days"] == 0

    def test_minimum_charge_floor(self, env: jinja2.Environment) -> None:
        r_raw = calc_bill(env, 80, "2026-04-24", "2026-06-25", apply_min_charge=False)
        assert r_raw["cost"] == 142.40
        assert r_raw["bill_with_min_charge"] == 200.00

        r_min = calc_bill(env, 80, "2026-04-24", "2026-06-25", apply_min_charge=True)
        assert r_min["cost"] == 200.00
        assert r_min["raw_cost"] == 142.40
        assert r_min["effective_rate"] == 2.50


class TestCrossSeasonProration:
    """Verify exact official Taipower day-ratio proration across Jun 1 and Oct 1."""

    def test_aug_to_oct_real_bill_match(self, env: jinja2.Environment) -> None:
        # Verified against actual Taipower 115/11 bill: 2026-08-26 ~ 2026-10-26 (62d: 36S/26NS), 1146 kWh = NT$3,339
        r = calc_bill(env, 1146, "2026-08-26", "2026-10-27")
        assert r["total_days"] == 62
        assert r["summer_days"] == 36
        assert r["non_summer_days"] == 26
        assert r["cycle_end_inclusive"] == "2026-10-26"
        assert r["cost"] == 3338.93
        assert round(r["cost"]) == 3339
        # Blended marginal rate: (36/62)*5.14 + (26/62)*4.24 = 4.7626
        assert r["rate"] == 4.7626
        assert r["effective_rate"] == 2.91

    def test_apr_to_jun_proration(self, env: jinja2.Environment) -> None:
        # 2026-04-24 ~ 2026-06-24 (62d: 24S / 38NS)
        r = calc_bill(env, 1146, "2026-04-24", "2026-06-25")
        assert r["total_days"] == 62
        assert r["summer_days"] == 24
        assert r["non_summer_days"] == 38
        expected = round((24 / 62) * 3540.64 + (38 / 62) * 3059.64, 2)
        assert r["cost"] == expected

    def test_year_wrap_dec_to_feb(self, env: jinja2.Environment) -> None:
        r = calc_bill(env, 500, "2026-12-23", "2027-02-23")
        assert r["total_days"] == 62
        assert r["summer_days"] == 0
        assert r["non_summer_days"] == 62
        assert r["cost"] == 1014.80


class TestRolloverAndGuards:
    """Verify weekday rounds, Dec snap-back, calendar mode, and invalid-input guards."""

    def test_weekday_rounds_and_dec_snapback_full_year(self, env: jinja2.Environment) -> None:
        # Matches all 6 verified 2026 cycles (62 + 60 + 62 + 62 + 62 + 57 = 365 days)
        expected = [
            ("2025-12-23", "2026-02-23"),
            ("2026-02-23", "2026-04-24"),
            ("2026-04-24", "2026-06-25"),
            ("2026-06-25", "2026-08-26"),
            ("2026-08-26", "2026-10-27"),
            ("2026-10-27", "2026-12-23"),
        ]
        for start, want in expected:
            assert next_read(env, start, 44, 23, "weekdays") == want

    def test_default_without_dec_snapback(self, env: jinja2.Environment) -> None:
        # Without dec_anchor_day, Oct 27 + 44 weekdays lands on Mon 2026-12-28
        assert next_read(env, "2026-10-27") == "2026-12-28"

    def test_odd_month_weekday_rounds(self, env: jinja2.Environment) -> None:
        # Odd-month household starting Mon 2026-01-12 -> +44 weekdays = Fri 2026-03-13 (60 days)
        assert next_read(env, "2026-01-12") == "2026-03-13"

    def test_calendar_mode_with_leap_year_clamping(self, env: jinja2.Environment) -> None:
        assert next_read(env, "2026-12-31", 44, None, "calendar") == "2027-02-28"
        assert next_read(env, "2027-12-31", 44, None, "calendar") == "2028-02-29"

    def test_safety_guards_never_divide_by_zero(self, env: jinja2.Environment) -> None:
        # next_read_str == start_str or < start_str or empty must fall back safely
        for bad_end in ("", "2026-10-27", "2026-10-01"):
            r = calc_bill(env, 500, "2026-10-27", bad_end)
            assert r["total_days"] > 0
            assert r["cost"] == 1014.80

        # Negative kWh clamps to 0
        r_neg = calc_bill(env, -15, "2026-10-27", "2026-12-23")
        assert r_neg["kwh"] == 0.0
        assert r_neg["cost"] == 0.0


class TestRepoManifestsAndYaml:
    """Validate HACS manifest, Blueprint YAML, and example configs."""

    def test_hacs_json(self) -> None:
        data = json.loads((REPO_ROOT / "hacs.json").read_text(encoding="utf-8"))
        assert data["filename"] == "taipower.jinja"
        assert (REPO_ROOT / data["filename"]).is_file()
        assert data["country"] == ["TW"]

    def test_blueprint_yaml_loads(self) -> None:
        class _BlueprintLoader(yaml.SafeLoader):
            pass

        _BlueprintLoader.add_constructor(
            "!input", lambda loader, node: f"!input {loader.construct_scalar(node)}"
        )

        bp = yaml.load(
            (REPO_ROOT / "blueprints" / "automation" / "taipower_cycle_reset.yaml").read_text(
                encoding="utf-8"
            ),
            Loader=_BlueprintLoader,
        )
        assert bp["blueprint"]["domain"] == "automation"
        assert bp["blueprint"]["source_url"].endswith("taipower_cycle_reset.yaml")
        assert "triggers" in bp and "conditions" in bp and "actions" in bp

    @pytest.mark.parametrize(
        "rel_path",
        [
            "examples/packages_taipower.yaml",
            "examples/dashboard_section.yaml",
        ],
    )
    def test_example_yaml_loads(self, rel_path: str) -> None:
        parsed = yaml.safe_load((REPO_ROOT / rel_path).read_text(encoding="utf-8"))
        assert isinstance(parsed, dict)
