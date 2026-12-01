"""
Step 1: download each bank's 10-K / 10-Q XBRL data straight from SEC EDGAR and save the facts as one CSV.

Why the filings themselves and not only the SEC "company facts" API?
  - The company-facts API skips any number that has a "dimension" (for example, the CET1 capital ratio
    is tagged by approach: Standardized vs Advanced). Capital ratios only exist with dimensions.
  - The API was missing Citigroup's 2026 10-Q numbers when this was built.
  So this script reads the XBRL instance file of every filing in data/filings.json.

Output: data/xbrl_facts.csv.gz  (one row per reported number, with the filing it came from)

How to run (only needed if you want to rebuild the data; the CSV is already saved):
  python src/extract_sec.py
The SEC asks every script to identify itself: put your own name and email in USER_AGENT.
"""
import csv, gzip, io, json, os, re, time
import requests
from lxml import etree

USER_AGENT = os.environ.get("SEC_USER_AGENT", "Your Name your.email@example.com")   # <- put your name/email here
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FILINGS = os.path.join(ROOT, "data", "filings.json")
OUT = os.path.join(ROOT, "data", "xbrl_facts.csv.gz")

# Dimensional facts are only kept for these topics (capital, credit, loans, deposits).
KEEP_DIM = re.compile(r"(Capital|Tier|RiskWeighted|Writeoff|WriteOff|ChargeOff|Recover|FinancingReceivable|Loans|Leverage|Deposits)", re.I)
NUMBER = re.compile(r"-?[\d.]+(E-?\d+)?")
FIELDS = ["ticker", "form", "accn", "filed", "prefix", "tag", "start", "end", "instant", "dims", "unit", "decimals", "value"]


def parse_instance(xml_bytes, ticker, filing):
    """Read one XBRL instance document and return a list of facts (dicts)."""
    contexts, rows = {}, []
    for _, el in etree.iterparse(io.BytesIO(xml_bytes), events=("end",), huge_tree=True):
        q = etree.QName(el)
        if q.localname == "context":
            period, dims = {}, {}
            for x in el.iter():
                name = etree.QName(x).localname
                if name in ("startDate", "endDate", "instant"):
                    period[name] = x.text.strip()
                elif name in ("explicitMember", "typedMember"):
                    dims[x.get("dimension")] = (x.text or "").strip() or "typed"
            contexts[el.get("id")] = (period, dims)
            el.clear()
            continue
        ctx = el.get("contextRef")
        if ctx is None:
            continue
        ns = q.namespace or ""
        prefix = ("us-gaap" if "fasb.org/us-gaap" in ns else "dei" if "/dei/" in ns
                  else "srt" if "fasb.org/srt" in ns else "custom")
        period, dims = contexts.get(ctx, ({}, {}))
        text = (el.text or "").strip()
        nil = el.get("{http://www.w3.org/2001/XMLSchema-instance}nil") == "true"
        if nil or (dims and not KEEP_DIM.search(q.localname)) or (prefix != "dei" and not NUMBER.fullmatch(text)):
            el.clear()
            continue
        rows.append(dict(ticker=ticker, form=filing["form"], accn=filing["accn"], filed=filing["filed"], prefix=prefix,
                         tag=q.localname, start=period.get("startDate", ""),
                         end=period.get("endDate", period.get("instant", "")), instant=int("instant" in period),
                         dims=json.dumps(dims, sort_keys=True) if dims else "", unit=el.get("unitRef", ""),
                         decimals=el.get("decimals", ""), value=text[:200]))
        el.clear()
    return rows


def instance_url(cik, accn):
    """Find the XBRL instance file inside an EDGAR filing folder."""
    folder = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}"
    items = requests.get(f"{folder}/index.json", headers={"User-Agent": USER_AGENT}, timeout=60).json()
    names = [i["name"] for i in items["directory"]["item"]]
    cands = [n for n in names if n.endswith("_htm.xml")] or \
            [n for n in names if n.endswith(".xml") and not re.search(r"_(cal|def|lab|pre)\.xml$|FilingSummary", n)]
    return f"{folder}/{cands[0]}"


def main():
    filings = json.load(open(FILINGS))
    all_rows = []
    for ticker, info in filings.items():
        for f in info["filings"]:
            url = instance_url(info["cik"], f["accn"])
            xml = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=120).content
            rows = parse_instance(xml, ticker, f)
            print(f"{ticker:4} {f['form']:5} period {f['period']}  {len(rows):5d} facts  {url.rsplit('/', 1)[-1]}")
            all_rows += rows
            time.sleep(0.2)   # be polite to the SEC (max 10 requests/second)
    with gzip.open(OUT, "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(all_rows)
    print(f"Saved {len(all_rows):,} facts to {OUT}")


if __name__ == "__main__":
    main()
