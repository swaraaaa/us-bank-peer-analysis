"""
Independent re-check: compare our cleaned numbers with the SEC "company facts" API, a second SEC source
built separately from the filing parser in extract_sec.py.  Writes outputs/crosscheck_companyfacts.csv.

  python src/verify_against_companyfacts.py
"""
import json, os
import pandas as pd
import requests

USER_AGENT = os.environ.get("SEC_USER_AGENT", "Your Name your.email@example.com")   # <- put your name/email here
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "cache")
CIK = {"JPM": 19617, "BAC": 70858, "C": 831001, "WFC": 72971, "GS": 886982, "MS": 895421}
PERIOD = {"2021": ("2021-01-01", "2021-12-31"), "2022": ("2022-01-01", "2022-12-31"), "2023": ("2023-01-01", "2023-12-31"),
          "2024": ("2024-01-01", "2024-12-31"), "2025": ("2025-01-01", "2025-12-31"),
          "9M25": ("2025-01-01", "2025-09-30"), "9M26": ("2026-01-01", "2026-09-30")}


def facts(cik):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"companyfacts_CIK{cik:010d}.json")
    if not os.path.exists(path):
        r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", headers={"User-Agent": USER_AGENT}, timeout=60)
        r.raise_for_status()
        json.dump(r.json(), open(path, "w"))
    return json.load(open(path))


def main():
    ours = pd.read_csv(os.path.join(ROOT, "outputs", "clean_financials_long.csv"), dtype={"period": str})
    ours = ours[~ours["item"].isin(["cet1_ratio"]) & ~ours.item.str.contains("shares")]
    rows = []
    for bank, cik in CIK.items():
        f = facts(cik)["facts"]["us-gaap"]
        for _, r in ours[ours.bank == bank].iterrows():
            if r.tag not in f or "USD" not in f[r.tag]["units"]:
                continue
            vals = f[r.tag]["units"]["USD"]
            if r.period in PERIOD:
                s, e = PERIOD[r.period]
                hits = [x for x in vals if x.get("start") == s and x["end"] == e]
            else:
                e = {"Sep25": "2025-09-30", "Sep26": "2026-09-30"}.get(r.period, f"{r.period}-12-31")
                hits = [x for x in vals if "start" not in x and x["end"] == e]
            if not hits:
                rows.append(dict(bank=bank, item=r["item"], period=r.period, ours=r.value, companyfacts=None, status="not in API"))
                continue
            latest = sorted(hits, key=lambda x: x["filed"])[-1]["val"] / 1e6
            rows.append(dict(bank=bank, item=r["item"], period=r.period, ours=r.value, companyfacts=latest,
                             status="match" if abs(latest - r.value) <= max(1.0, abs(r.value) * 0.001) else "DIFFERENT"))
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(ROOT, "outputs", "crosscheck_companyfacts.csv"), index=False)
    print(out.status.value_counts().to_string())
    print(out[out.status == "DIFFERENT"].to_string(index=False))


if __name__ == "__main__":
    main()
