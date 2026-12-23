# Empirical Quantile Model: Bitcoin cycle position

A static page that charts the **Empirical Quantile Model (EQM)** from the preprint
[*The Empirical Quantile Model: A Walk-Forward Measure of Bitcoin's Cycle Position*](https://zenodo.org/records/25303627)
by [@btcanalytica](https://x.com/btcanalytica) (December 2026, doi:10.5281/zenodo.25303627).

It shows:

- Bitcoin's daily close inside the model's quantile bands (1–99%, 10–90%, 20–80%, median), with buttons to color the close when it touches a chosen pair of bands
- the **EQM Risk**, the percentile of today's price within its own recent distribution, next to the walk-forward power-law quantile regression and the log-price variant
- the lookback window the model picks each day
- readings at past cycle tops and lows, and the paper's Table 7 (first reading at or below 10% since the 2025 top) brought up to date

Every reading is walk-forward: it uses only prices known on that day.

## View locally

The page loads its data with `fetch`, so serve the folder instead of opening the file:

```sh
python3 -m http.server 8000
# open http://localhost:8000
```

## Rebuild the data

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/update_data.py
```

Requires Python 3.12 or newer (the deposited model script uses 3.12 f-string syntax). The script:

1. downloads `eqm_replication.py` and `eqm_data.xlsx` from the Zenodo record into `.cache/` and checks their SHA-256 against the deposited files;
2. extends `data/kraken_closes.csv` with Kraken XBT/USD daily closes (UTC) up to the last complete day. Kraken's API only returns the last 720 days, so this file keeps the history;
3. runs the deposited model functions unchanged on the paper's Investing.com prices (to 6 Oct 2025) followed by the Kraken closes, and writes `data/eqm_series.json`.

A full run takes about two minutes. On the 279 days both sources cover, Kraken's closes matched Investing.com's within 0.3% (median 0.03%), and the extended run reproduces the paper's Table 7.

## GitHub Pages

`.github/workflows/pages.yml` deploys the site on every push to `main`, and once a day (01:15 UTC) rebuilds the data, commits it and redeploys. To turn it on: **Settings > Pages > Build and deployment > Source: GitHub Actions**. Run it by hand from the Actions tab with *Run workflow*.

## Files

- `index.html`: the page (styles, layout and chart code)
- `js/dash-lite.js`: a small runtime that loads the data and runs the page's drawings
- `data/eqm_series.json`: the model's daily output (generated; don't edit by hand)
- `data/kraken_closes.csv`: Kraken daily closes from 7 Oct 2025 (generated)
- `scripts/update_data.py`: rebuilds both data files

## Credits and caveats

The model, its code and the price data to 6 Oct 2025 come from the Zenodo record (text CC BY 4.0, code MIT). Later prices come from Kraken's public API. d3 is loaded from jsDelivr.

The EQM describes where price sits now, not where it will go. The paper itself finds its advantage over the benchmarks is not statistically significant on two cycles. Not investment advice.
