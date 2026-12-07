# Changelog

All notable changes to this project will be documented in this file.

## [v1.0.0] - 2026-12-07

### Added
- Official **2025-10-01 (`114/10/1`)** Taipower residential non-TOU (`表燈住商・住宅用非時間電價`) 6-tier rates (confirmed frozen through December 2026).
- Sept 1, 2025 minimum charge floor (`NT$100/mo` = `NT$200/2mo`), exposed as `bill_with_min_charge` and optionally enforced via `apply_min_charge=true`.
- Exact official cross-season (June 1 – September 30) day-ratio proration across arbitrary bi-monthly billing dates.
- Cycle-blended marginal rate (`rate`, strict `<` tier cutoffs) designed for accurate Home Assistant Energy Dashboard `entity_energy_price` integration.
- Pure, event-driven `as_function` macros (`macro_taipower_bill` and `macro_taipower_next_read`) with zero `now()` polling.
- Generalized rollover prediction supporting Taipower's 44 Mon–Fri weekday rounds (22 rounds/month), optional December year-end snap-back day, and `+2 calendar months` mode.
- Reusable Home Assistant Automation Blueprint (`blueprints/automation/taipower_cycle_reset.yaml`) for automatic cycle archiving, meter reset, and date rollover.
- Example `/config/packages/taipower.yaml` sensor package, Sections dashboard cards, and full `pytest` + HACS GitHub Actions validation.
