# Home Assistant — Taipower Bi-Monthly Billing Template (台電雙月電費計算範本)

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=YOUR_GITHUB_USERNAME&repository=ha-taipower-bimonthly-template&category=template)
[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FYOUR_GITHUB_USERNAME%2Fha-taipower-bimonthly-template%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Ftaipower_cycle_reset.yaml)
[![Validate](https://github.com/YOUR_GITHUB_USERNAME/ha-taipower-bimonthly-template/actions/workflows/validate.yaml/badge.svg)](https://github.com/YOUR_GITHUB_USERNAME/ha-taipower-bimonthly-template/actions/workflows/validate.yaml)
<!-- ha-marketplace:exclude-end -->

A **zero-custom-integration**, pure native Home Assistant Jinja2 macro library (`custom_templates/taipower.jinja`) + Automation Blueprint for calculating **Taiwan Power Company (台電) residential non-TOU bi-monthly electricity bills (表燈住商・住宅用非時間電價)** from any local `utility_meter` kWh sensor.

---

## Why Native `custom_templates` Instead of a Custom Integration?

Local Taipower billing requires **zero external API calls**—it is pure deterministic math on your local energy meter (`kWh`) and billing cycle dates. Wrapping it in a Python custom integration exposes you to Home Assistant Core API deprecations (`CONN_CLASS_*`, `OptionsFlow`, `SensorEntity`), 30-second polling DB bloat, and full HA restarts for simple tariff edits.

| Feature | Legacy Custom Integrations | **This Template Repo** |
| :--- | :--- | :--- |
| **HA Core API breakage risk** | High (breaks across HA releases) | **Zero** (pure HA native Jinja + YAML) |
| **June 1 / Oct 1 cross-season proration** | Hard binary switch (`now.month in [6..9]`, ~8% bill error) | **Exact official day-ratio proration** (`summer_days / total_days`) |
| **Shifting Taipower meter-read dates** | Hardcoded `% 60` or fixed calendar day | **UI-editable `下次抄表日` helper + 44-weekday auto-rollover** |
| **Recorder / DB load** | 30s polling (~20,000 rows/week) | **100% event-driven** (zero polling, zero `now()`) |
| **Energy Dashboard reconciliation** | `device_class: monetary` schema error on `TWD/kWh` | **Valid `TWD/kWh` (`measurement`) cycle-blended marginal rate** |
| **Future Taipower rate updates** | Patch Python + full HA restart | **Marketplace/HACS update or 6-line edit, zero restart** |

---

## Official Taipower Rates Included

- **Tariff Schedule:** `2025-10-01` (`114年10月1日`) Residential Non-TOU (`表燈住商・住宅用非時間電價`) — residential rates confirmed frozen in December 2026.
- **Minimum Charge (底度費, effective `2025-09-01`):** `NT$100/month` = **`NT$200/2 months`** (break-even `112.36 kWh/2mo`). Exposed in `bill_with_min_charge` by default, or enforced directly on `.cost` via `apply_min_charge=true`.

| Tier | Monthly kWh | Bi-Monthly kWh (×2) | Summer (`6/1–9/30`) TWD/kWh | Non-Summer (`10/1–5/31`) TWD/kWh |
| :-: | :--- | :--- | :---: | :---: |
| 1 | ≤120 | ≤240 | `1.78` | `1.78` |
| 2 | 121–330 | 241–660 | `2.55` | `2.26` |
| 3 | 331–500 | 661–1,000 | `3.80` | `3.13` |
| 4 | 501–700 | 1,001–1,400 | `5.14` | `4.24` |
| 5 | 701–1,000 | 1,401–2,000 | `6.44` | `5.27` |
| 6 | >1,000 | >2,000 | `8.86` | `7.03` |

> **Verified against a real Taipower bill:** For a 62-day cross-season cycle (`36` summer + `26` non-summer days) at `1,146 kWh`, `macro_taipower_bill` outputs **`3,338.93 TWD`** vs. Taipower's billed **`NT$3,339`** (exact to the dollar).

---

## Quick Start (English)

### 1. Install `taipower.jinja`
- **Via HA Marketplace / HACS (Recommended):** Add this repository under category **Template** and click **Download**. Home Assistant installs `taipower.jinja` into `/config/custom_templates/taipower.jinja` and reloads it automatically.
- **Manual:** Copy [`taipower.jinja`](taipower.jinja) to `/config/custom_templates/taipower.jinja`, then call `homeassistant.reload_custom_templates`.

### 2. Create Required Helpers (`Settings → Devices & Services → Helpers`)
1. **Utility Meter** (`utility_meter`):
   - Source: your whole-home daily or lifetime `kWh` sensor
   - Meter reset cycle: **`No cycle`** (`cycle: none` — reset is handled atomically by the Blueprint *after* archiving)
   - Example entity ID: `sensor.main_power_bimonthly_energy`
2. **Two Date-Only `input_datetime` Helpers** (`Date` checked, `Time` unchecked):
   - `input_datetime.taipower_cycle_start` → set to your latest bill's **本次抄表日** (e.g., `2026-10-27`)
   - `input_datetime.taipower_next_read_date` → set to your latest bill's **下次抄表日** (e.g., `2026-12-23`)
3. *(Optional)* Archive helpers for past-cycle tracking:
   - `input_number.last_bimonthly_energy_kwh`, `input_number.last_bimonthly_energy_cost`, `input_text.last_bimonthly_billing_period`

### 3. Add the Template Sensors Package
Enable packages in `/config/configuration.yaml` (requires one initial HA restart if newly added):

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Copy [`examples/packages_taipower.yaml`](examples/packages_taipower.yaml) to `/config/packages/taipower.yaml`, update `sensor.main_power_bimonthly_energy` if your Utility Meter has a different entity ID, then reload templates (`Tools → YAML → Template entities`).

This creates 3 event-driven, restart-persistent sensors:
- **`sensor.taipower_current_rate`** (`TWD/kWh`, `state_class: measurement`) — cycle-prorated marginal rate for **Energy Dashboard**
- **`sensor.taipower_effective_rate`** (`TWD/kWh`, `state_class: measurement`) — average rate (`當期每度平均電價`)
- **`sensor.taipower_bimonthly_cost`** (`TWD`, `device_class: monetary`) — estimated bill with rich attributes (`tier`, `next_tier_kwh`, `bill_with_min_charge`, `cycle_start`, `cycle_end_inclusive`, `next_read_date`, `summer_days`, `non_summer_days`, `tariff_version`)

### 4. Wire Into Energy Dashboard
In **Settings → Dashboards → Energy → Electricity grid → Grid consumption**, edit your grid source(s), choose **Use an entity with current price**, and select **`sensor.taipower_current_rate`**.

> **Why marginal rate (not average rate)?** HA Energy Dashboard integrates `ΔkWh × price`. Integrating the cycle-blended marginal rate across the full billing cycle equals the exact prorated Taipower tiered bill (even across split-phase `La` + `Lb` grid legs). Feeding the average rate instead understates a cross-season bill by ~24%.

### 5. Import the Automatic Reset & Rollover Blueprint
Click the **Import Blueprint** badge at the top (or copy [`blueprints/automation/taipower_cycle_reset.yaml`](blueprints/automation/taipower_cycle_reset.yaml)), pick your Utility Meter + date helpers (+ optional archive helpers), and save.

- **How Taipower meter-reading cycles work:** Taipower schedules residential meter reading in ~22 working-day rounds per month (**44 Mon–Fri weekdays** per bi-monthly cycle = `60` or `62` calendar days), and some even-month routes snap back early in December for year-end accounting close (e.g., `57` days). The Blueprint auto-predicts your next read date, and whenever a new bill arrives you can tap `input_datetime.taipower_next_read_date` on your dashboard to match the printed `下次抄表日` exactly.

### 6. Optional Dashboard Section
See [`examples/dashboard_section.yaml`](examples/dashboard_section.yaml) for a clean 12-column Sections view layout.

---

## 快速安裝指南（繁體中文）

本專案採用 Home Assistant 原生 `custom_templates/taipower.jinja` 搭配 Trigger-Based Template 感測器與自動化藍圖，**不需安裝任何 Python 第三方整合**，徹底避免 HA 改版導致整合報錯、30 秒輪詢寫入資料庫膨脹及無跨季分攤誤差。

### 內建特色
1. **最新電價（114/10/1 生效，2026 年 12 月確認民生凍漲）：** 完整支援表燈住宅非時間電價 6 段累進費率與 114/9/1 起實施之最低底度費（雙月 NT$200）。
2. **精準跨季按日分攤（6/1、10/1）：** 依實際計費期間 `[cycle_start, next_read_date)` 自動計算夏月／非夏月天數比例，解決傳統整合直接用 `month in [6,7,8,9]` 造成跨季帳單誤差高達 ~8% 的問題。
3. **貼合台電實際抄表輪次：** 內建 44 個工作日（週一至週五）推算邏輯與可選 12 月年底結算歸位日，並可直接在儀表板修改 `下次抄表日`，帳單寄來一鍵對齊。
4. **能源儀表板（Energy Dashboard）正確整合：** 提供「當期邊際單價」`sensor.taipower_current_rate` 供能源儀表板即時積分，以及「當期每度平均電價」`sensor.taipower_effective_rate` 供圖表顯示。

### 安裝步驟
1. **安裝範本檔：** 透過 HACS / HA Marketplace（類別選擇 **Template**）安裝本儲存庫；或手動將 `taipower.jinja` 放到 `/config/custom_templates/taipower.jinja` 後執行 `homeassistant.reload_custom_templates`。
2. **建立輔助項目（設定 → 裝置與服務 → 輔助項目）：**
   - 建立 **Utility Meter（電表）**：來源選擇你的總用電度數感測器，重置週期選擇 **無週期（No cycle）**。
   - 建立兩個 **日期（僅日期）** 輔助項目：`input_datetime.taipower_cycle_start`（填入本次抄表日）與 `input_datetime.taipower_next_read_date`（填入帳單上的下次抄表日）。
3. **加入感測器設定：** 參考 [`examples/packages_taipower.yaml`](examples/packages_taipower.yaml) 放入 `/config/packages/taipower.yaml`，並於 `configuration.yaml` 開啟 `packages: !include_dir_named packages`。
4. **設定能源儀表板：** 在電網用電來源的電價欄位選擇 **`sensor.taipower_current_rate`**。
5. **匯入自動歸零藍圖：** 點擊頁首 **Import Blueprint** 按鈕匯入 [`blueprints/automation/taipower_cycle_reset.yaml`](blueprints/automation/taipower_cycle_reset.yaml)，即可於每次抄表日 00:00 自動封存上期電費、歸零電表並推進下期日期。

---

## Macro API Reference

### `macro_taipower_bill(kwh, start_str, next_read_str='', apply_min_charge=false, weekdays=44, dec_anchor_day=none, mode='weekdays')`

Returns a native dictionary (via `| as_function`):

| Key | Type | Description |
| :--- | :--- | :--- |
| `cost` | `float` | Estimated bill in TWD (rounded to 2 decimals) |
| `raw_cost` | `float` | Pure progressive energy charge without minimum-charge floor |
| `bill_with_min_charge` | `float` | `max(raw_cost, 200.0)` |
| `rate` | `float` | Cycle-blended marginal rate (`TWD/kWh`, 4 decimals) |
| `effective_rate` | `float` | Average effective rate `cost / kwh` (`TWD/kWh`, 2 decimals) |
| `tier` | `int` | Current progressive tier (`1`–`6`) |
| `next_tier_kwh` | `float \| None` | Remaining kWh until next tier (`None` in Tier 6) |
| `cycle_start` | `str` | Cycle start date (`YYYY-MM-DD`) |
| `cycle_end_inclusive` | `str` | Last inclusive day of cycle (`next_read_date - 1 day`) |
| `next_read_date` | `str` | Next meter reading date (`YYYY-MM-DD`) |
| `total_days` / `summer_days` / `non_summer_days` | `int` | Exact day breakdown across `[cycle_start, next_read_date)` |
| `summer_rate` / `non_summer_rate` | `float` | Unblended tier marginal rates |
| `tariff_version` | `str` | Effective date of embedded tariff schedule (`"2025-10-01"`) |

### `macro_taipower_next_read(start_str, weekdays=44, dec_anchor_day=none, mode='weekdays')`

Returns the predicted next meter-reading date (`YYYY-MM-DD`).

---

## Updating Rates in the Future

When Taiwan's Electricity Price Review Committee (`電價費率審議會`) updates residential tariffs:
1. Edit the 6-row `TIERS` list (and `TARIFF_VERSION`) in `taipower.jinja`.
2. Update expected values in `tests/test_taipower_macro.py` and verify CI passes.
3. Tag a new GitHub Release (e.g., `v1.1.0`) so Marketplace/HACS users receive the update automatically.

## License

[MIT](LICENSE)
