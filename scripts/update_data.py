"""Rebuild data/eqm_series.json: the daily series of the Empirical Quantile Model (EQM).

1. Downloads the model code and price file from the Zenodo record (doi:10.5281/zenodo.25303627) into .cache/,
   and checks their SHA-256 against the deposited versions.
2. Extends data/kraken_closes.csv with Kraken XBT/USD daily closes (UTC) up to the last complete day.
   Kraken's API only returns the last 720 days, so the file keeps the history.
3. Runs the deposited model functions unchanged on Investing.com prices to 6 Oct 2025 (the paper's data)
   followed by the Kraken closes, and writes the walk-forward readings, bands and benchmark percentiles.

usage: python scripts/update_data.py          (Python 3.12+, numpy, pandas, openpyxl)
"""
import csv, datetime as dt, hashlib, importlib.util, json, os, sys, urllib.request
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, '.cache')
KRAKEN_CSV = os.path.join(ROOT, 'data', 'kraken_closes.csv')
OUT_JSON = os.path.join(ROOT, 'data', 'eqm_series.json')
RECORD = 'https://zenodo.org/api/records/25303627/files/{}/content'
DEPOSIT = {'eqm_replication.py': 'd5c2d86c0e46ee2abfc80bb324820fbbf49218d2cd85feb30c4df107977c0944',
           'eqm_data.xlsx': '3a6673c2d7cf2d664d5bbbace4c4de0b857be60246a73fb23532a096e1d6c67d'}
UA = {'User-Agent': 'btc-eqm-data-update'}


def fetch(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def deposit_file(name):
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        open(path, 'wb').write(fetch(RECORD.format(name), timeout=120))
    digest = hashlib.sha256(open(path, 'rb').read()).hexdigest()
    if digest != DEPOSIT[name]:
        os.remove(path)
        sys.exit(f'{name}: SHA-256 {digest} does not match the deposited file; removed it, nothing written')
    return path


def update_kraken(last_complete):
    rows = {}
    if os.path.exists(KRAKEN_CSV):
        with open(KRAKEN_CSV) as f:
            rows = {r['date']: float(r['close']) for r in csv.DictReader(f)}
    start = min(rows) if rows else '2025-10-07'
    since = max(pd.Timestamp(max(rows) if rows else start) - pd.Timedelta(days=5), pd.Timestamp('2025-10-01'))
    data = json.loads(fetch(f'https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440&since={int(since.timestamp())}'))
    if data.get('error'):
        sys.exit(f'Kraken API error: {data["error"]}')
    res = data['result']; candles = res[[k for k in res if k != 'last'][0]]
    new = 0
    for c in candles:
        day = dt.datetime.fromtimestamp(c[0], dt.UTC).date().isoformat()
        if start <= day <= last_complete:
            new += day not in rows
            rows[day] = float(c[4])
    days = sorted(rows)
    gaps = [d for a, d in zip(days, days[1:]) if (pd.Timestamp(d) - pd.Timestamp(a)).days != 1]
    if gaps:
        sys.exit(f'Kraken closes have gaps before {gaps[:3]}; nothing written')
    with open(KRAKEN_CSV, 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['date', 'close']); w.writerows([d, rows[d]] for d in days)
    print(f'kraken closes: {days[0]} .. {days[-1]} ({len(days)} days, {new} new)')
    return pd.DataFrame({'Date': pd.to_datetime(days), 'Price': [rows[d] for d in days]})


def main():
    spec = importlib.util.spec_from_file_location('eqm', deposit_file('eqm_replication.py'))
    M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
    inv = M.load(deposit_file('eqm_data.xlsx'))
    last_complete = (dt.datetime.now(dt.UTC).date() - dt.timedelta(days=1)).isoformat()
    kdf = update_kraken(last_complete)

    ov = inv.merge(kdf, on='Date', suffixes=('_inv', '_kr'))
    if len(ov):
        dev = (ov['Price_kr'] / ov['Price_inv'] - 1).abs() * 100
        print(f'overlap {len(ov)} days: median |diff| {dev.median():.2f}%, max {dev.max():.2f}%')
    ext = kdf[kdf['Date'] > M.EVAL_END]
    df = pd.concat([inv.assign(src='Investing.com'), ext.assign(src='Kraken')], ignore_index=True)
    if (df['Date'].diff().dt.days.iloc[1:] != 1).any():
        sys.exit('price series has gaps; nothing written')
    p = df['Price'].values.astype(float); d = df['Date']; n = len(p)
    ath = int(df.index[df['Date'] >= M.ANCHOR][0])

    # the model, its log-price variant and the walk-forward power-law quantile regression
    z = M.expanding_z(p); R, Wday = M.fit_windows(z, ath, n, M.GRID); u = M.walk_forward_pit(R, Wday, M.GRID)
    B = M.bands(z, p, Wday, ath, n)
    zl, _, _ = M.log_z(p); Rl, Wl = M.fit_windows(zl, ath, n, M.GRID); ul = M.walk_forward_pit(Rl, Wl, M.GRID)
    E = (d >= M.EVAL_START).values & (d <= M.EVAL_END).values & ~np.isnan(u)   # evaluation days, for the diagnostics call only
    F, y = M.qr_walk_forward(p, d, ath, n); uq, _ = M.qr_diagnostics(F, y, p, d, ath, n, E)

    lv = {'b01': 0.01, 'b10': 0.10, 'b20': 0.20, 'b50': 0.50, 'b80': 0.80, 'b90': 0.90, 'b99': 0.99}
    sig = lambda v: float(f'{v:.4g}')
    pct = lambda v: round(float(v) * 100, 1)
    rows = []
    for t in np.where(~np.isnan(u))[0]:
        day = d.iloc[t]
        period = 'Run-in' if day < M.EVAL_START else ('Evaluation' if day <= M.EVAL_END else 'Test window')
        r = {'date': str(day.date()), 'price': float(f'{p[t]:.6g}'), 'risk': pct(u[t]), 'qr': pct(uq[t]), 'logv': pct(ul[t]),
             'window': int(Wday[t]), 'period': period, 'source': df['src'].iloc[t]}
        for key, q in lv.items(): r[key] = sig(B[M.QS.index(q), t])
        rows.append(r)
    last = rows[-1]
    print(f"rows {len(rows)}: {rows[0]['date']} .. {last['date']}; last close ${last['price']:,.0f}, "
          f"Risk {last['risk']}%, regression {last['qr']}%, log variant {last['logv']}%, window {last['window']}")

    meta = [{'label': 'update_data.py', 'value': open(__file__).read(), 'type': 'code', 'lang': 'python'},
            {'label': 'Model code', 'value': f'eqm_replication.py, Zenodo record 25303627 (doi:10.5281/zenodo.25303627), SHA-256 {DEPOSIT["eqm_replication.py"]}'},
            {'label': 'Input', 'value': f'eqm_data.xlsx (Investing.com BTC/USD closes, {inv.Date.iloc[0].date()} to {inv.Date.iloc[-1].date()}) + Kraken XBT/USD daily closes (UTC), {ext.Date.iloc[0].date()} to {ext.Date.iloc[-1].date()}'},
            {'label': 'Built', 'value': dt.datetime.now(dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}]
    with open(OUT_JSON, 'w') as f:
        json.dump({'rows': rows, 'meta': meta}, f, separators=(',', ':'))
    print('wrote', os.path.relpath(OUT_JSON, ROOT))


if __name__ == '__main__':
    main()
