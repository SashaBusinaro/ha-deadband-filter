# ha-deadband-filter

[![Validate][validate-badge]][validate-url]
[![Lint][lint-badge]][lint-url]
[![Tests][tests-badge]][tests-url]
[![HACS Custom][hacs-badge]][hacs-url]
[![Release][release-badge]][release-url]
[![License][license-badge]][license-url]

[validate-badge]: https://img.shields.io/github/actions/workflow/status/SashaBusinaro/ha-deadband-filter/validate.yml?style=for-the-badge&label=Validate
[validate-url]: https://github.com/SashaBusinaro/ha-deadband-filter/actions/workflows/validate.yml
[lint-badge]: https://img.shields.io/github/actions/workflow/status/SashaBusinaro/ha-deadband-filter/lint.yml?style=for-the-badge&label=Lint
[lint-url]: https://github.com/SashaBusinaro/ha-deadband-filter/actions/workflows/lint.yml
[tests-badge]: https://img.shields.io/github/actions/workflow/status/SashaBusinaro/ha-deadband-filter/test.yml?style=for-the-badge&label=Tests
[tests-url]: https://github.com/SashaBusinaro/ha-deadband-filter/actions/workflows/test.yml
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5?style=for-the-badge&logo=homeassistantcommunitystore&logoColor=white
[hacs-url]: https://www.hacs.xyz/docs/faq/custom_repositories/
[release-badge]: https://img.shields.io/github/v/release/SashaBusinaro/ha-deadband-filter?style=for-the-badge&color=blue
[release-url]: https://github.com/SashaBusinaro/ha-deadband-filter/releases
[license-badge]: https://img.shields.io/github/license/SashaBusinaro/ha-deadband-filter?style=for-the-badge
[license-url]: https://github.com/SashaBusinaro/ha-deadband-filter/blob/main/LICENSE

A lightweight, high-performance Home Assistant custom integration that creates a **deadband-filtered derived sensor** for high-frequency numeric sources (power meters, voltage, temperature, battery load).

It **reduces database writes to SQLite by 90–95%** by eliminating background jitter in memory, while maintaining instant reactivity on significant changes and preserving 100% compatibility with **Long-Term Statistics (LTS)**.

---

## Key Features

- **90–95% SQLite Write Reduction**: Raw fluctuations are filtered in memory; no database commit occurs unless thresholds are reached. Only the static `source` attribute is exposed on the entity state, preserving 100% `state_attributes` deduplication in Home Assistant's recorder.
- **Immediate Peak Reactivity**: Significant spikes or drops are published instantly with zero delay.
- **Flexible Update Criteria**:
  - **Absolute variation ($\Delta$)**: $|v_{\text{current}} - v_{\text{last}}| \ge \text{delta}$ (e.g. $\ge 15\,\text{W}$).
  - **Percentage variation (%)**: $\frac{|v_{\text{current}} - v_{\text{last}}|}{|v_{\text{last}}|} \ge \text{percentage}$ (e.g. $\ge 5\%$).
  - **Threshold Combination Mode (`mode`)**:
    - **`all` (default — AND / $\max(\Delta, p\%)$)**: Both `delta` and `percentage` must be satisfied when both are configured. `delta` acts as a noise floor at low loads while `percentage` scales the deadband proportionally at high loads.
    - **`any` (OR / $\min(\Delta, p\%)$)**: Publishes as soon as either `delta` or `percentage` is satisfied.
  - **Heartbeat timeout ($\Delta t$)**: Always evaluated in **OR** with value thresholds — forces a publication if no update has occurred for a preset duration (e.g. 5 minutes).
  - **Availability tracking**: Transitions between available and unavailable/unknown immediately mirror the source.
- **Automatic Metadata Inheritance & Device Linking (LTS Ready)**:
  - Automatically links to the source entity's Home Assistant device (for UI config entries).
  - Inherits `unit_of_measurement`, `device_class`, `state_class`, and `icon`, and restores state in native units across restarts.
- **Dual Configuration & Diagnostics**: Setup via **YAML** or via the **UI Helpers** interface with runtime reconfiguration via Options Flow and downloadable Home Assistant Diagnostics.

---

## Installation

### Step 1: Install the Integration

**Prerequisites:** This integration requires Home Assistant 2026.8.0 or newer and [HACS](https://hacs.xyz/) (Home Assistant Community Store) to be installed.

Click the button below to open the integration directly in HACS:

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=SashaBusinaro&repository=ha-deadband-filter&category=integration)

Then:

1. Click "Download" to install the integration
2. **Restart Home Assistant** (required after installation)

> [!NOTE]
> The My Home Assistant redirect will first take you to a landing page. Click the button there to open your Home Assistant instance.

<details>
<summary><strong>Manual Installation (Advanced)</strong></summary>

If you prefer not to use HACS:

1. Download the `custom_components/deadband_filter/` folder from this repository
2. Copy it to your Home Assistant's `custom_components/` directory
3. Restart Home Assistant

</details>

### Step 2: Configure the Integration

**Important:** Complete Step 1 and restart Home Assistant before proceeding.

#### Option 1: One-Click Setup

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=deadband_filter)

#### Option 2: Manual Setup (UI)

1. Go to **Settings** → **Devices & Services**
2. Click **"+ Add Integration"** (or go to **Helpers** → **"+ Create Helper"**)
3. Search for "Deadband Filter"
4. Follow the setup wizard

#### Option 3: YAML Configuration

Add the sensor platform under `sensor:` in your `configuration.yaml`:

```yaml
sensor:
  - platform: deadband_filter
    source: sensor.power_home_instant
    name: "Power Home Filtered"       # Optional (defaults to source name with 'Filtered' suffix)
    delta: 15                         # Optional (minimum absolute variation to publish)
    percentage: 5                     # Optional (minimum % variation, e.g. 5 for 5%)
    mode: all                         # Optional ('all' = AND/max [default], 'any' = OR/min)
    heartbeat: 00:05:00               # Optional (time period or seconds, e.g. 300)
    precision: 1                      # Optional (decimal rounding precision, 0-10)
    unique_id: power_home_filtered    # Optional
```

---

## Maximizing Database Savings with Recorder

To achieve the full 90–95% reduction in disk I/O and SQLite storage, exclude the noisy raw source entity from your Home Assistant `recorder`:

```yaml
recorder:
  exclude:
    entities:
      - sensor.power_home_instant # Raw noisy sensor excluded from DB
```

The filtered sensor (`sensor.power_home_filtered`) will record clean, deadband-filtered data into SQLite, and Home Assistant's statistics engine will automatically compile hourly and 5-minute Long-Term Statistics from it.

---

## Configuration Reference

| Parameter | Type | Required | Default | Description |
|---|---|---|---|---|
| `source` | `string` | **Yes** | — | The entity ID of the numeric source sensor. |
| `name` | `string` | No | `{Source Name} Filtered` | Custom friendly name. |
| `delta` | `float` | No | — | Minimum positive absolute difference $|v_{\text{current}} - v_{\text{last}}|$ to trigger a publish. |
| `percentage` | `float` | No | — | Minimum positive percentage difference to trigger a publish (e.g. `5` for 5%). |
| `mode` | `string` | No | `all` | Combination logic when both `delta` and `percentage` are set: `all` (AND / $\max(\Delta, p\%)$) or `any` (OR / $\min(\Delta, p\%)$). |
| `heartbeat` | `time / int` | No | — | Maximum positive duration before forcing an update (e.g. `00:05:00` or `300` seconds). Always evaluated in OR. |
| `precision` | `int` | No | — | Number of decimal places (`0`–`10`) to round values to before filtering. |
| `unique_id` | `string` | No | — | Unique identifier for YAML entity management in the UI registry. |

> [!NOTE]
> At least one of `delta`, `percentage`, or `heartbeat` must be specified.

---

## License

MIT — see [LICENSE](LICENSE).
