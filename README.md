# YVR Weather for Kindle v1.4

A weather dashboard for a landscape Kindle Paperwhite 4. It pairs a surface analysis chart of the northeast Pacific and western Canada with observations from Vancouver International Airport (YVR).

I built this to see the pressure systems and fronts approaching Vancouver alongside the conditions at the airport. The dashboard updates with each new analysis, so it can stay on an e‑ink screen for hours between refreshes.

**Project status** — The Python renderer has been tested with Environment and Climate Change Canada (ECCC) data. This repository covers image generation and publishing. Offline display and a single scheduled wake-up have been confirmed on the Kindle. Repeated online updates still need a device test.

## What the display shows

- A regional crop of the Northern Hemisphere surface analysis, with an approximate YVR marker.
- Temperature, dew point, relative humidity, temperature–dew point spread, wind, visibility, sky conditions and pressure at the chart time.
- Three-hour changes in temperature, relative humidity (percentage points), wind speed and pressure. Missing comparison data appears as two dashes.

The renderer converts the YVR observation time to UTC and requires an exact match with the chart. If the airport report is missing, the workflow leaves the published files untouched and retries on its next run. The Vancouver display uses the configured UTC−7 offset and the custom label “PST”.

For pressure, the renderer prefers the CYVR METAR sea-level pressure at the chart time and exactly three hours earlier. If either report is missing, it uses ECCC pressure for both readings, rounded to whole hPa. It never mixes sources for a pressure change.

## Publish with GitHub Actions

Use a repository with `main` as its default branch. A public repository lets the display download the image without storing a GitHub token.

1. Put [weather.py](weather.py) and this README in the repository root. Put [weather.yml](.github/workflows/weather.yml) in `.github/workflows/`.
2. Enable GitHub Actions and make sure the workflow can write to `main`. It requests `contents: write` to commit the generated files.
3. Open **Actions → YVR weather → Run workflow**, select **main**, and start the first run.
4. Open the successful run’s **Summary** for the direct PNG URL. Replace the final filename with `version.txt` to get the matching version URL.

Pushing changes to `weather.py` or `.github/workflows/weather.yml` on main triggers a run. Generated images and manifests do not trigger another run. The summary links to the resulting image and shows its analysis time and the check time in Vancouver. The commit next to a run in the Actions list is its starting revision.

The workflow requests runs every ten minutes from 2 h 43 min to 3 h 53 min after each analysis, then at minutes 13 and 43 in the remaining hours. After the expected analysis arrives, scheduled runs skip the downloads and rendering until the next window. Manual runs always check all four charts. GitHub can delay or drop scheduled jobs. These are target times, with no delivery guarantee.

| Analysis UTC | Vancouver (UTC−7) | First scheduled check | First Kindle check |
| --- | --- | --- | --- |
| 00Z | 17:00 previous day | 19:43 | 20:07 |
| 06Z | 23:00 previous day | 01:43 | 02:07 |
| 12Z | 05:00 | 07:43 | 08:07 |
| 18Z | 11:00 | 13:43 | 14:07 |

Kindle times refer to v1.4 scheduled mode. While the chart is missing, it retries every ten minutes until four hours after analysis and every thirty minutes thereafter. It checks the manifest before downloading an image. If the device is already showing the same file, it skips the redraw.

## Generated files

| File | Contents |
| --- | --- |
| `kindle_yvr_weather.png` | 1072 × 1448, 8-bit grayscale, rotated 90° clockwise for the Kindle. Rotate it counterclockwise to preview it on a computer. |
| `version.txt` | The chart’s UTC Unix timestamp in seconds, a space, and the SHA-256 hash of the PNG. |

A display client can fetch the small version file first. If the hash matches its cached image, it can skip the PNG download. If the hash changes, the client should verify the new PNG against the published hash before replacing its local copy.

## How the latest chart is selected

ECCC publishes four analysis cycles each day, at 00Z, 06Z, 12Z and 18Z. Their publication times can vary.

The script downloads all four charts from the **Complete (Northern Hemispheric coverage)** column and reads the UTC date and hour printed in each chart’s lower-left corner. It compares the full timestamps across date boundaries. For example, 00Z on December 16 is six hours newer than 18Z on December 15.

When the analysis time and render version are unchanged, the script keeps the existing PNG, including its sidebar. A new render version refreshes the layout once. Temperature and dew point use one decimal place, even when the source supplies a whole number. When a newer analysis appears, it fetches the station reports and renders the image. The workflow checks the image dimensions, grayscale mode, timestamp and checksum before committing both files together.

If a chart cannot be verified or the newest available analysis is older than the published image, the run fails and the previous files remain available. The timestamp reader depends on the current ECCC chart layout and digit shapes. If updates stop, check the Actions log for a failed chart or a layout change.

## Run locally

Use Python 3.10 or later. The workflow runs Python 3.12 with DejaVu Sans fonts.

```sh
python -m pip install "Pillow>=11,<13" "lxml>=5,<7"
python weather.py
```

Both output files are saved beside `weather.py`. The script runs once and exits. Open the PNG manually to inspect it.

## Data sources

- [ECCC surface analysis charts](https://weather.gc.ca/analysis/index_e.html)
- [ECCC Vancouver International Airport past 24 hours](https://weather.gc.ca/past_conditions/index_e.html?station=yvr)
- [NOAA Aviation Weather Center METAR API](https://aviationweather.gov/data/api/) for CYVR

This independent project crops and annotates the original chart for a personal e-ink display. The data feeds are rolling windows. The workflow checks that the PNG's AnalysisUTC and ObservationUTC fields agree before publication.
