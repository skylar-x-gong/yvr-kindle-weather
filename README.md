# YVR Weather for Kindle

A weather dashboard for a landscape Kindle Paperwhite 4. It pairs a surface analysis chart of the northeast Pacific and western Canada with observations from Vancouver International Airport (YVR).

I built this to see the pressure systems and fronts approaching Vancouver alongside the conditions at the airport. The dashboard updates with each new analysis, so it can stay on an e‑ink screen for hours between refreshes.

**Project status** — The Python renderer has been tested with Environment and Climate Change Canada (ECCC) data. This repository covers image generation and publishing. Offline display and scheduled wake-ups on the Kindle are still awaiting hardware tests.

## What the display shows

- A regional crop of the Northern Hemisphere surface analysis, with an approximate YVR marker.
- Temperature, dew point, relative humidity, temperature–dew point spread, station pressure, three-hour pressure change, wind and weather.
- Daily high and low temperatures, total precipitation and maximum gust.

The chart shows **mean sea level pressure**. The sidebar shows **station pressure**. The chart and station reports have separate timestamps because archived observations can lag behind the analysis. The renderer uses a fixed UTC−7 offset for the Vancouver chart time. The current layout labels that line “PST”.

## Publish with GitHub Actions

Use a repository with `main` as its default branch. A public repository lets the display download the image without storing a GitHub token.

1. Put [weather.py](weather.py) and this README in the repository root. Put [weather.yml](.github/workflows/weather.yml) in `.github/workflows/`.
2. Enable GitHub Actions and make sure the workflow can write to `main`. It requests `contents: write` to commit the generated files.
3. Open **Actions → YVR weather → Run workflow**, select **main**, and start the first run.
4. Open the successful run’s **Summary** for the direct PNG URL. Replace the final filename with `version.txt` to get the matching version URL.

The workflow is scheduled for minute **23 of every hour**. Uploading the files alone does not trigger a run. GitHub Pages is optional and the workflow uses raw GitHub URLs directly.

## Generated files

| File | Contents |
| --- | --- |
| `kindle_yvr_weather.png` | 1072 × 1448, 8-bit grayscale, rotated 90° clockwise for the Kindle. Rotate it counterclockwise to preview it on a computer. |
| `version.txt` | The chart’s UTC Unix timestamp in seconds, a space, and the SHA-256 hash of the PNG. |

A display client can fetch the small version file first. If the hash matches its cached image, it can skip the PNG download. If the hash changes, the client should verify the new PNG against the published hash before replacing its local copy.

## How the latest chart is selected

ECCC publishes four analysis cycles each day, at 00Z, 06Z, 12Z and 18Z. Their publication times can vary.

The script downloads all four charts from the **Complete (Northern Hemispheric coverage)** column and reads the UTC date and hour printed in each chart’s lower-left corner. It compares the full timestamps across date boundaries. For example, 00Z on December 16 is six hours newer than 18Z on December 15.

When the analysis time is unchanged, the script keeps the existing PNG, including its sidebar. When a newer analysis appears, it fetches the station reports and renders the image. The workflow checks the image dimensions, grayscale mode, timestamp and checksum before committing both files together.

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
- [ECCC hourly observations](https://climate.weather.gc.ca/climate_data/hourly_data_e.html?climate_id=1108395&timeframe=1)
- [ECCC daily observations](https://climate.weather.gc.ca/climate_data/daily_data_e.html?climate_id=1108395&timeframe=2)

Station **VANCOUVER INTL** · Climate ID **1108395**. This independent project crops and annotates the original chart for a personal e‑ink display.
