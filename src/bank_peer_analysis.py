"""
Big US bank peer analysis: JPMorgan (JPM), Bank of America (BAC), Citigroup (C), Wells Fargo (WFC),
Goldman Sachs (GS) and Morgan Stanley (MS).  FY2021-FY2025 plus LTM to Sep 30, 2026.

Pipeline (each step is one function below):
  1. load_facts()        read the SEC XBRL facts saved by src/extract_sec.py
  2. build_financials()  pick one clean number per bank / line item / period, and record where it came from
  3. validate()          accounting checks, restatement check, tag-change log
  4. compute_ratios()    bank ratios: NII/assets, efficiency, ROA/ROE/ROTCE, DuPont, credit, capital, growth, P/B
  5. run_sql()           load everything into SQLite and rank the banks with SQL (sql/peer_scorecard.sql)
  6. make_charts()       PNG charts in charts/ and the summary image in images/
  7. save_outputs()      CSVs + one Excel workbook in outputs/

Run:  pip install -r requirements.txt   then   python src/bank_peer_analysis.py
All money amounts are in $ millions unless a column says otherwise.
"""
import json, os, sqlite3
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA, OUT, CHARTS, IMAGES = (os.path.join(ROOT, d) for d in ("data", "outputs", "charts", "images"))

BANKS = ["JPM", "BAC", "C", "WFC", "GS", "MS"]
NAMES = {"JPM": "JPMorgan Chase", "BAC": "Bank of America", "C": "Citigroup", "WFC": "Wells Fargo",
         "GS": "Goldman Sachs", "MS": "Morgan Stanley"}
MODEL = {"JPM": "Universal bank", "BAC": "Universal bank", "C": "Universal bank", "WFC": "Universal bank",
         "GS": "Investment bank", "MS": "Investment bank"}
YEARS = [2021, 2022, 2023, 2024, 2025]
LTM = "LTM Sep-26"

# --------------------------------------------------------------------------------------------
# Which XBRL tag holds each line item.  Tags are tried in order; the first one reported for a
# period is used.  Companies switch tags over time (e.g. Citi moved from "FinancingReceivable-
# AllowanceForCreditLossesWriteOffs" to "...ExcludingAccruedInterest...Writeoff" in 2025), so most
# items have more than one candidate.  Every choice is written to outputs/clean_financials_long.csv.
# --------------------------------------------------------------------------------------------
FLOW_TAGS = {   # income statement items (amounts for a period)
    "nii": ["InterestIncomeExpenseNet"],
    "nonint_income": ["NoninterestIncome"],
    "revenue_reported": ["Revenues"],
    "nonint_expense": ["NoninterestExpense"],
    "pretax_income": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                      "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "income_tax": ["IncomeTaxExpenseBenefit"],
    "net_income": ["NetIncomeLoss"],
    "ni_common": ["NetIncomeLossAvailableToCommonStockholdersBasic"],
    "minority_interest": ["NetIncomeLossAttributableToNoncontrollingInterest",
                          "NetIncomeLossAttributableToNonredeemableNoncontrollingInterest"],
    "discontinued_ops": ["IncomeLossFromDiscontinuedOperationsNetOfTax",
                         "IncomeLossFromDiscontinuedOperationsNetOfTaxAttributableToReportingEntity"],
    "writeoffs": ["FinancingReceivableExcludingAccruedInterestAllowanceForCreditLossWriteoff",
                  "FinancingReceivableAndNetInvestmentInLeaseExcludingAccruedInterestAllowanceForCreditLossWriteoff",
                  "FinancingReceivableAllowanceForCreditLossesWriteOffs",
                  "FinancingReceivableAllowanceForCreditLossWriteoff", "AllowanceForLoanAndLeaseLossesWriteOffs"],
    "recoveries": ["FinancingReceivableExcludingAccruedInterestAllowanceForCreditLossRecovery",
                   "FinancingReceivableAndNetInvestmentInLeaseExcludingAccruedInterestAllowanceForCreditLossRecovery",
                   "FinancingReceivableAllowanceForCreditLossesRecovery"],
}
STOCK_TAGS = {  # balance sheet items (amounts on a date)
    "assets": ["Assets"],
    "deposits": ["Deposits"],
    "loans": ["FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss", "NotesReceivableGross"],
    "allowance": ["FinancingReceivableAllowanceForCreditLossExcludingAccruedInterest",
                  "FinancingReceivableAndNetInvestmentInLeaseAllowanceForCreditLossExcludingAccruedInterest",
                  "FinancingReceivableAllowanceForCreditLosses", "LoansAndLeasesReceivableAllowance"],
    "equity": ["StockholdersEquity"],
    "preferred": ["PreferredStockValue", "PreferredStockRedeemableAndNonRedeemableValue", "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount",
                  "PreferredStockIncludingAdditionalPaidInCapital", "PreferredStockCarryingValue",
                  "PreferredStockValueOutstanding"],
    "goodwill": ["Goodwill"],
    "intangibles": ["IntangibleAssetsNetExcludingGoodwill"],
    "shares_out": ["CommonStockSharesOutstanding"],
    "shares_issued": ["CommonStockSharesIssued"],
    "treasury_shares": ["TreasuryStockCommonShares", "TreasuryStockShares"],
    # JPM reports goodwill, mortgage servicing rights (MSRs) and other intangibles as one line
    "gw_msr_intangibles": ["GoodwillServicingAssetsAtFairValueAndOtherIntangibleAssets",
                           "GoodwillServicingAssetsatFairValueandOtherIntangibleAssets"],
    "msr": ["ServicingAssetAtFairValueAmount"],
}
# Loans: each bank's balance-sheet "total loans" line uses a different tag.
LOAN_TAGS = {
    "JPM": ["FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLossesNetOfDeferredIncome"],
    "WFC": ["FinancingReceivableAndNetInvestmentInLeaseExcludingAccruedInterestBeforeAllowanceForCreditLoss",
            "NotesReceivableGross"],
    "GS": ["LoansAndLeasesReceivableGrossCarryingAmount", "NotesReceivableGross"],
    "MS": ["FinancingReceivableIncludingHeldForSaleBeforeAllowanceForCreditLoss"],   # held for investment + held for sale
}
CET1_TAGS = ["CommonEquityTierOneCapitalRatio", "CommonEquityTier1CapitaltoRiskWeightedAssets", "TierOneCommonCapitalRatio"]
FLOW_PERIODS = {**{str(y): (f"{y}-01-01", f"{y}-12-31") for y in YEARS},
                "9M25": ("2025-01-01", "2025-09-30"), "9M26": ("2026-01-01", "2026-09-30")}
STOCK_DATES = {**{str(y): f"{y}-12-31" for y in [2020] + YEARS}, "Sep25": "2025-09-30", "Sep26": "2026-09-30"}


# ---------------------------------------------------------------- 1. load
def load_facts():
    df = pd.read_csv(os.path.join(DATA, "xbrl_facts.csv.gz"), dtype=str, keep_default_na=False)
    df["num"] = pd.to_numeric(df["value"], errors="coerce")
    df["dec"] = pd.to_numeric(df["decimals"].replace("INF", "99"), errors="coerce").fillna(-99)
    return df


# ---------------------------------------------------------------- 2. clean dataset
def _pick(facts, bank, item, tags, start, end, instant):
    """Return the chosen fact for one bank / item / period, plus a restatement check."""
    f = facts[(facts.ticker == bank) & (facts.dims == "") & (facts.end == end) & facts.num.notna()
              & (facts.instant == ("1" if instant else "0"))]
    if not instant:
        f = f[f.start == start]
    for tag in tags:
        hits = f[f.tag == tag]
        if hits.empty:
            continue
        # most precise value first (some later filings repeat old numbers rounded to billions), then latest filing
        best = hits.sort_values(["dec", "filed"]).iloc[-1]
        precise = hits[hits.dec >= best.dec - 0]        # same precision only, so rounding is not called a restatement
        spread = precise.num.max() - precise.num.min()
        return dict(bank=bank, item=item, value=best.num / (1 if "shares" in item else 1e6), tag=tag, accn=best.accn,
                    form=best.form, filed=best.filed, n_filings=precise.accn.nunique(),
                    restated_by=(spread / 1e6 if "shares" not in item else spread))
    return None


def build_financials(facts):
    rows = []
    for bank in BANKS:
        for item, tags in FLOW_TAGS.items():
            for per, (s, e) in FLOW_PERIODS.items():
                r = _pick(facts, bank, item, tags, s, e, False)
                if r: rows.append({**r, "period": per})
        for item, tags in STOCK_TAGS.items():
            tags = LOAN_TAGS.get(bank, tags) if item == "loans" else tags
            for per, d in STOCK_DATES.items():
                r = _pick(facts, bank, item, tags, None, d, True)
                if r: rows.append({**r, "period": per})
        rows += _cet1(facts, bank)
    # BAC and Citi do not XBRL-tag their capital ratios in 10-Qs: those two numbers are typed in from the
    # 10-Q text (data/manual_capital_ratios.csv keeps the exact quote and accession number).
    manual = pd.read_csv(os.path.join(DATA, "manual_capital_ratios.csv"))
    have = {(r["bank"], r["period"]) for r in rows if r["item"] == "cet1_ratio"}
    for _, m in manual.iterrows():
        per = {v: k for k, v in STOCK_DATES.items()}[m.date]
        if (m.bank, per) not in have:
            rows.append(dict(bank=m.bank, item="cet1_ratio", period=per, value=m.cet1_ratio, tag="10-Q text (not XBRL-tagged)",
                             accn=m.accession, form="10-Q", filed="", n_filings=1, restated_by=0.0))
    long = pd.DataFrame(rows)
    long["name"] = long.bank.map(NAMES)
    return long


def _cet1(facts, bank):
    """CET1 ratio for the holding company, Standardized approach (falls back to the un-split figure, e.g. MS)."""
    f = facts[(facts.ticker == bank) & facts.tag.isin(CET1_TAGS) & (facts.instant == "1") & facts.num.notna()].copy()
    f["d"] = f.dims.apply(lambda s: json.loads(s) if s else {})
    holdco = f.d.apply(lambda d: "dei:LegalEntityAxis" not in d and
                       d.get("srt:ConsolidatedEntitiesAxis", "srt:ParentCompanyMember") in ("srt:ParentCompanyMember", "srt:ConsolidatedEntitiesMember"))
    f = f[holdco]
    f["num"] = np.where(f.num > 1, f.num / 100, f.num)      # one old GS filing tagged 14.7 instead of 0.147
    f["approach"] = f.d.apply(lambda d: d.get("us-gaap:RiskWeightedAssetsCalculationMethodologyAxis", ""))
    out = []
    for per, d in STOCK_DATES.items():
        g = f[f.end == d]
        std = g[g.approach.str.contains("Standardized")]
        g = std if not std.empty else g[g.approach == ""]
        if g.empty:
            continue
        best = g.sort_values("filed").iloc[-1]
        out.append(dict(bank=bank, item="cet1_ratio", period=per, value=best.num, tag=best.tag + (" [Standardized]" if not std.empty else ""),
                        accn=best.accn, form=best.form, filed=best.filed, n_filings=g.accn.nunique(),
                        restated_by=g.num.max() - g.num.min()))
    return out


def wide(long):
    """bank x period table with one column per item, plus derived items."""
    w = long.pivot_table(index=["bank", "period"], columns="item", values="value", aggfunc="first").reset_index()
    w["shares"] = w.shares_out.fillna(w.shares_issued - w.treasury_shares) / 1e6          # millions of shares
    # JPM: other intangibles = combined line - goodwill - MSRs
    w["intangibles"] = w.intangibles.fillna(w.gw_msr_intangibles - w.goodwill - w.msr)
    # WFC does not tag "other intangibles" separately (they are small); treated as zero, noted in the README
    w.loc[w.bank == "WFC", "intangibles"] = w.loc[w.bank == "WFC", "intangibles"].fillna(0)
    w["revenue"] = w.nii + w.nonint_income
    w["provision"] = w.revenue - w.nonint_expense - w.pretax_income     # income statement identity
    w["nco"] = w.writeoffs - w.recoveries.fillna(0)
    w["common_equity"] = w.equity - w.preferred.fillna(0)
    w["tce"] = w.common_equity - w.goodwill.fillna(0) - w.intangibles.fillna(0)  # tangible common equity
    return w


# ---------------------------------------------------------------- 3. validation
def validate(long, w):
    checks = []
    fl = w[w.period.isin(FLOW_PERIODS)].copy()
    # a) revenue identity: NII + noninterest income = total net revenue (where a total is tagged)
    m = fl.revenue_reported.notna()
    for _, r in fl[m].iterrows():
        checks.append(("Revenue = NII + noninterest income", r.bank, r.period, r.revenue, r.revenue_reported))
    # b) net income check: pre-tax income - tax + discontinued operations - minority interest = reported net income
    for _, r in fl.iterrows():
        calc = r.pretax_income - r.income_tax + np.nan_to_num(r.discontinued_ops) - np.nan_to_num(r.minority_interest)
        checks.append(("Net income = pre-tax - tax + disc. ops - minority int.", r.bank, r.period, calc, r.net_income))
    # c) balance sheet sense checks
    st = w[w.period.isin(STOCK_DATES)]
    for _, r in st.iterrows():
        if pd.notna(r.loans):
            checks.append(("Loans < total assets", r.bank, r.period, r.loans, r.assets))
        checks.append(("Deposits < total assets", r.bank, r.period, r.deposits, r.assets))
    c = pd.DataFrame(checks, columns=["check", "bank", "period", "calculated", "reported"])
    c["diff"] = c.calculated - c.reported
    c["diff_pct"] = c["diff"] / c.reported.abs()
    c["pass"] = np.where(c.check.str.contains("<"), c.calculated < c.reported, c.diff_pct.abs() <= 0.005)
    # restatements: same item/period reported with different values in different filings
    rest = long[(long.restated_by.abs() > 0) & (long.n_filings > 1)][["bank", "item", "period", "value", "restated_by", "tag", "n_filings"]]
    # tag changes: an item whose tag differs across periods for the same bank
    tc = (long.groupby(["bank", "item"]).tag.nunique().reset_index().query("tag > 1")
          .merge(long.groupby(["bank", "item"]).apply(lambda g: "; ".join(f"{p}: {t}" for p, t in zip(g.period, g.tag)),
                                                       include_groups=False).rename("tags_by_period").reset_index()))
    missing = [(b, i, p) for b in BANKS for i in ["nii", "nonint_income", "nonint_expense", "pretax_income", "net_income",
               "ni_common", "assets", "deposits", "loans", "equity", "cet1_ratio"] for p in list(FLOW_PERIODS) + list(STOCK_DATES)
               if ((p in FLOW_PERIODS) == (i in FLOW_TAGS)) and not (i == "cet1_ratio" and p == "Sep25") and long[(long.bank == b) & (long.item == i) & (long.period == p)].empty]
    return c, rest, tc, pd.DataFrame(missing, columns=["bank", "item", "period"])


# ---------------------------------------------------------------- 4. ratios
def _flows(w, bank, per):
    r = w[(w.bank == bank)].set_index("period")
    cols = ["nii", "nonint_income", "revenue", "nonint_expense", "provision", "pretax_income", "income_tax",
            "net_income", "ni_common", "nco"]
    if per == LTM:   # last twelve months = FY2025 + 9M 2026 - 9M 2025
        return r.loc["2025", cols] + r.loc["9M26", cols] - r.loc["9M25", cols]
    return r.loc[per, cols]


def compute_ratios(w, prices):
    out = []
    for bank in BANKS:
        r = w[w.bank == bank].set_index("period")
        for per in [str(y) for y in YEARS] + [LTM]:
            f = _flows(w, bank, per)
            beg, end = ("Sep25", "Sep26") if per == LTM else (str(int(per) - 1), per)
            b, e = r.loc[beg], r.loc[end]
            avg = lambda c: np.nanmean([b[c], e[c]])
            x = dict(bank=bank, period=per, revenue=f.revenue, net_income=f.net_income, ni_common=f.ni_common,
                     assets=e.assets, loans=e.loans, deposits=e.deposits, common_equity=e.common_equity, tce=e.tce)
            # profitability
            x["roa"] = f.net_income / avg("assets")
            x["roe"] = f.ni_common / avg("common_equity")
            x["rotce"] = f.ni_common / avg("tce")
            x["nii_to_avg_assets"] = f.nii / avg("assets")          # NIM proxy (see README)
            x["efficiency_ratio"] = f.nonint_expense / f.revenue
            x["fee_share_of_revenue"] = f.nonint_income / f.revenue
            # DuPont (common-equity basis): ROE = margin x asset yield x equity multiplier
            x["dupont_net_margin"] = f.ni_common / f.revenue
            x["dupont_asset_yield"] = f.revenue / avg("assets")
            x["dupont_equity_multiplier"] = avg("assets") / avg("common_equity")
            x["dupont_check"] = x["dupont_net_margin"] * x["dupont_asset_yield"] * x["dupont_equity_multiplier"] - x["roe"]
            # where the revenue goes: expenses, credit costs, then pre-tax profit
            x["provision_to_revenue"] = f.provision / f.revenue
            x["pretax_margin"] = f.pretax_income / f.revenue
            # credit quality
            x["provision_to_avg_loans"] = f.provision / avg("loans")
            x["nco_ratio"] = f.nco / avg("loans")
            x["allowance_to_loans"] = e.allowance / e.loans
            # balance sheet, growth and capital
            x["loan_growth"] = e.loans / b.loans - 1
            x["deposit_growth"] = e.deposits / b.deposits - 1
            x["loan_to_deposit"] = e.loans / e.deposits
            x["equity_to_assets"] = e.equity / e.assets
            x["cet1_ratio"] = e.get("cet1_ratio", np.nan)
            out.append(x)
    ratios = pd.DataFrame(out)
    # valuation, LTM only (prices on Nov 30, 2026; balance sheet Sep 30, 2026)
    ltm = ratios[ratios.period == LTM].set_index("bank")
    sh = w[w.period == "Sep26"].set_index("bank").shares
    val = pd.DataFrame({"price": prices.set_index("ticker").close, "shares_mm": sh})
    val["bvps"] = ltm.common_equity / val.shares_mm
    val["tbvps"] = ltm.tce / val.shares_mm
    val["ltm_eps"] = ltm.ni_common / val.shares_mm
    val["p_b"] = val.price / val.bvps
    val["p_tbv"] = val.price / val.tbvps
    val["p_e"] = val.price / val.ltm_eps
    val["market_cap_bn"] = val.price * val.shares_mm / 1000
    val["rotce_ltm"] = ltm.rotce
    val = val.reset_index().rename(columns={"index": "bank"})
    return ratios, val


# ---------------------------------------------------------------- 5. SQL
def run_sql(w, ratios, val):
    db = os.path.join(OUT, "bank_peers.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    w.to_sql("financials", con, index=False)
    ratios.to_sql("ratios", con, index=False)
    val.to_sql("valuation", con, index=False)
    pd.DataFrame({"bank": BANKS, "name": [NAMES[b] for b in BANKS], "model": [MODEL[b] for b in BANKS]}).to_sql("banks", con, index=False)
    con.executescript(open(os.path.join(ROOT, "sql", "peer_scorecard.sql")).read())
    scorecard = pd.read_sql("SELECT * FROM scorecard ORDER BY overall_rank", con)
    universal = pd.read_sql("SELECT * FROM scorecard_universal ORDER BY overall_rank", con)
    con.close()
    return scorecard, universal


def scorecard_sensitivity(scorecard):
    """Does the winner change if we drop one of the six categories? (a simple robustness check)"""
    cats = ["rank_profitability", "rank_efficiency", "rank_credit", "rank_capital", "rank_consistency", "rank_funding"]
    rows = []
    for drop in [None] + cats:
        use = [c for c in cats if c != drop]
        avg = scorecard.set_index("bank")[use].mean(axis=1).sort_values()
        rows.append(dict(dropped=drop or "(none)", first=avg.index[0], second=avg.index[1], last=avg.index[-1],
                         order=" > ".join(avg.index)))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 6. charts
from charts import make_charts   # noqa: E402  (kept in a separate file to keep this one readable)


# ---------------------------------------------------------------- 7. outputs
def save_outputs(long, w, checks, rest, tc, missing, ratios, val, scorecard, universal):
    os.makedirs(OUT, exist_ok=True)
    long.to_csv(os.path.join(OUT, "clean_financials_long.csv"), index=False)
    ratios.to_csv(os.path.join(OUT, "ratios.csv"), index=False)
    val.to_csv(os.path.join(OUT, "valuation_ltm.csv"), index=False)
    scorecard.to_csv(os.path.join(OUT, "scorecard.csv"), index=False)
    universal.to_csv(os.path.join(OUT, "scorecard_universal_banks.csv"), index=False)
    checks.to_csv(os.path.join(OUT, "validation_checks.csv"), index=False)
    rest.to_csv(os.path.join(OUT, "restatements.csv"), index=False)
    tc.to_csv(os.path.join(OUT, "tag_changes.csv"), index=False)
    # Excel workbook: one sheet per table, LTM summary first
    keep = ["rotce", "roe", "roa", "efficiency_ratio", "nii_to_avg_assets", "fee_share_of_revenue", "nco_ratio",
            "provision_to_avg_loans", "allowance_to_loans", "cet1_ratio", "loan_to_deposit", "loan_growth", "deposit_growth",
            "dupont_net_margin", "dupont_asset_yield", "dupont_equity_multiplier"]
    ltm = ratios[ratios.period == LTM].set_index("bank")[keep].T
    with pd.ExcelWriter(os.path.join(OUT, "bank_peer_analysis.xlsx")) as xw:
        scorecard.to_excel(xw, sheet_name="Scorecard", index=False)
        universal.to_excel(xw, sheet_name="Scorecard_Universal", index=False)
        ltm.to_excel(xw, sheet_name="LTM_Ratios")
        val.to_excel(xw, sheet_name="Valuation", index=False)
        for k in ["rotce", "efficiency_ratio", "nco_ratio", "cet1_ratio", "nii_to_avg_assets"]:
            ratios.pivot(index="period", columns="bank", values=k)[BANKS].to_excel(xw, sheet_name=f"Trend_{k}"[:31])
        w.to_excel(xw, sheet_name="Clean_Financials", index=False)
        long.to_excel(xw, sheet_name="Sources_by_Number", index=False)
        checks.to_excel(xw, sheet_name="Validation", index=False)
        rest.to_excel(xw, sheet_name="Restatements", index=False)
        tc.to_excel(xw, sheet_name="Tag_Changes", index=False)
    return ltm


def main():
    prices = pd.read_csv(os.path.join(DATA, "prices.csv"))
    facts = load_facts()
    long = build_financials(facts)
    w = wide(long)
    checks, rest, tc, missing = validate(long, w)
    ratios, val = compute_ratios(w, prices)
    scorecard, universal = run_sql(w, ratios, val)
    sens = scorecard_sensitivity(scorecard)
    sens.to_csv(os.path.join(OUT, "scorecard_sensitivity.csv"), index=False)
    make_charts(ratios, val, scorecard, w, CHARTS, IMAGES)
    save_outputs(long, w, checks, rest, tc, missing, ratios, val, scorecard, universal)
    # ---- print a short report
    pd.set_option("display.width", 200)
    print(f"Clean numbers: {len(long):,}   Validation checks: {len(checks)}  passed: {int(checks['pass'].sum())}")
    print("Failed checks:\n", checks[~checks['pass']].to_string(index=False) if (~checks['pass']).any() else "none")
    print("Missing core items:\n", missing.to_string(index=False) if len(missing) else "none")
    print("\nLTM ratios (to Sep 30, 2026):")
    show = ["rotce", "roe", "roa", "efficiency_ratio", "nii_to_avg_assets", "nco_ratio", "cet1_ratio", "loan_to_deposit"]
    print((ratios[ratios.period == LTM].set_index("bank")[show] * 100).round(2).to_string())
    print("\nValuation (prices Nov 30, 2026):")
    print(val.round(2).to_string(index=False))
    print("\nScorecard:")
    print(scorecard.to_string(index=False))
    print("\nScorecard sensitivity (drop one category at a time):")
    print(sens.to_string(index=False))
    print("\nScorecard, 4 universal banks only:")
    print(universal.to_string(index=False))


if __name__ == "__main__":
    main()
