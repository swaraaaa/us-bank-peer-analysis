# Big US Bank Peer Analysis: JPM, BAC, C, WFC, GS, MS

**Bottom line:** the six largest US banks reach strong results in different ways.
- **JPMorgan** leads on the most measures. It has the lowest cost per dollar of revenue (efficiency ratio 51.9%), the highest return on tangible common equity of the four universal banks (ROTCE 22.2%), and the steadiest returns since 2021.
- **Morgan Stanley** has the highest ROTCE (24.5%) and the strongest capital (CET1 14.9%), from a fee-based model.
- **Goldman Sachs** has the biggest improvement in returns, from 8.0% in 2023 to 21.0%.
- **Wells Fargo** has the lowest loan losses of the universal banks (0.40%) and is growing again after its asset cap was removed in 2025.
- **Bank of America** has the second-steadiest returns of the group and an efficiency ratio that improved every year from 2021 to 2025.
- **Citigroup** has the most improvement still in progress. It is in a multiyear transformation, and its ROTCE has more than doubled from 4.9% (2023) to 10.6%.

Across all six, the stock market pays more for banks that earn higher returns on their equity (R² = 0.97).

| LTM to Sep 30, 2026 | JPM | BAC | C | WFC | GS | MS |
|---|---|---|---|---|---|---|
| ROTCE (return on tangible common equity) | 22.2% | 15.1% | 10.6% | 16.1% | 21.0% | 24.5% |
| ROA (return on assets) | 1.37% | 0.94% | 0.69% | 1.06% | 1.11% | 1.34% |
| Efficiency ratio (costs ÷ revenue) | 51.9% | 61.9% | 60.5% | 63.6% | 61.9% | 66.4% |
| Net interest income ÷ avg assets | 2.13% | 1.87% | 2.35% | 2.28% | 0.75% | 0.76% |
| Net charge-offs ÷ avg loans | 0.62% | 0.45% | 1.16% | 0.40% | 0.25% | 0.09% |
| CET1 capital ratio, Sep 30, 2026 | 14.0% | 10.9% | 12.8% | 10.0% | 12.4% | 14.9% |
| Price ÷ tangible book (Nov 30, 2026) | 2.89x | 1.67x | 1.16x | 1.83x | 2.37x | 3.18x |

Every company number comes from the banks' own SEC filings (10-K and 10-Q XBRL data). Share prices are Nasdaq closing prices on Nov 30, 2026. Every number in the output files keeps the XBRL tag and the filing it came from.

![Summary dashboard](images/summary.png)

**Quick start**
- **Python:** `pip install -r requirements.txt`, then `python src/bank_peer_analysis.py`. It prints the results, rebuilds all charts and writes the output files. It runs offline from the saved SEC data in `data/`.
- **Notebook:** `notebooks/bank_peer_analysis.ipynb` runs the same steps and shows the tables and charts.
- **Excel:** `outputs/bank_peer_analysis.xlsx` holds the ratios, the clean financials and the source of every number.
- **Rebuild the data from the SEC (optional):** `python src/extract_sec.py`. Put your name and email in `USER_AGENT` first, because the SEC asks every script to identify itself.

---

## 1. Files

| File | What it is |
|---|---|
| `src/extract_sec.py` | Downloads the XBRL data from 42 SEC filings (six banks × five 10-Ks + two 10-Qs) and saves every reported number. |
| `src/bank_peer_analysis.py` | The main pipeline: clean → validate → ratios → SQL scorecard → charts → output files. |
| `src/charts.py` | The seven charts and the summary image. |
| `src/verify_against_companyfacts.py` | An independent cross-check against a second SEC source, the "company facts" API. |
| `sql/peer_scorecard.sql` | The peer comparison, written in SQL with `RANK() OVER (...)` window functions. |
| `notebooks/bank_peer_analysis.ipynb` | A step-by-step walkthrough with outputs. |
| `data/xbrl_facts.csv.gz` | The 116,801 facts extracted from the filings. |
| `data/filings.json` | The 42 filings used (form, period, accession number). |
| `data/prices.csv` | Closing prices on Nov 30, 2026 (Nasdaq.com). |
| `data/manual_capital_ratios.csv` | Two CET1 ratios copied from 10-Q text, with the exact quotes (see Section 7). |
| `data/reported_metrics.csv` | Each bank's own reported ratios, used to check this project's definitions (see Section 5). |
| `outputs/` | Clean financials, ratios, valuation, scorecards, validation results, the SQLite database and the Excel workbook. |
| `charts/` | Seven PNG charts. |
| `images/summary.png` | The dashboard shown above. |

---

## 2. The idea in one paragraph

Banks make money in two ways. They lend out deposits at a higher rate than they pay on them (**net interest income**), and they charge fees for advice, trading, cards and wealth management (**noninterest income**). Out of that revenue they pay their costs and set money aside for loans that may go bad (**provisions**). What is left, compared with the shareholders' money tied up in the business, is the **return on equity**. So for each bank I ask: how profitable is it, how efficient, how safe is its lending, how much capital cushion does it hold, and how steady has it been? Then I check whether the stock market rewards the banks that score well.

---

## 3. Step by step, in plain English

### Step 1: Get the data (`src/extract_sec.py`)
- **Source:** the XBRL data inside each filing on SEC EDGAR. XBRL is the machine-readable version of the 10-K and 10-Q.
- **Filings:** the FY2021–FY2025 10-Ks and the Q3 2025 and Q3 2026 10-Qs for all six banks, 42 filings in total.
- **Why read the filings directly instead of only the SEC's company-facts API?**
  - Capital ratios (CET1) are tagged with "dimensions" such as Standardized vs. Advanced approach, and the API leaves out every number that has a dimension.
  - The API was also missing Citigroup's 2026 10-Q numbers.

### Step 2: Clean the data, one number per bank, line item and period
- **Fallback tags:** each line item has a list of possible XBRL tags, tried in order. Banks change tags over time (for example, Citi switched its charge-off tags in 2025), and each bank labels "total loans" differently.
- **Latest filing wins:** when the same number appears in several filings, the latest one is used, so restated figures replace the originals. The most precise version is preferred, because later 10-Ks sometimes repeat old numbers rounded to the billion.
- **LTM (last twelve months)** = FY2025 + first nine months of 2026 − first nine months of 2025. Both nine-month figures come from the Q3 2026 10-Q, so they are on the same accounting basis.
- **Sources kept:** every number in `outputs/clean_financials_long.csv` shows its tag, accession number and filing date.

### Step 3: Validate the data (157 checks, all pass)
- **Revenue check:** net interest income + noninterest income = total net revenue, for every bank that tags a total (JPM, BAC, C).
- **Net income check:** pre-tax income − tax + discontinued operations − minority interest = reported net income, for every bank and period. This check first failed for Citi, Wells Fargo and Morgan Stanley. The gap turned out to be profits that belong to minority shareholders, so I added that item and the check now passes.
- **Balance-sheet sense checks:** loans and deposits are smaller than total assets.
- **Restatements found** (`outputs/restatements.csv`):
  - **Bank of America** restated 2023 and 2024. Its 2025 10-K says it changed its accounting for certain tax-related equity investments in Q4 2025 and applied the change retrospectively. For 2024, noninterest income rose from $45.8B to $49.8B and income tax from $2.1B to $6.3B, while net income moved by only $0.16B. Restated revenue is higher, so mixing old and new filings would make BAC's efficiency ratio look inconsistent from year to year.
  - **Wells Fargo** restated 2021 and 2022 after adopting the long-duration insurance accounting standard (ASU 2018-12) retrospectively in 2023. 2021 net income moved by $0.56B.

### Step 4: Ratios (`compute_ratios`)
"Average" means the average of the starting and ending balance for the period.

| Ratio | Formula | What it tells you |
|---|---|---|
| ROTCE | Net income to common ÷ avg tangible common equity | Return on the shareholders' "hard" capital. The headline profit measure for banks. |
| ROE | Net income to common ÷ avg common equity | The same, but counting goodwill as capital. |
| ROA | Net income ÷ avg total assets | Profit per dollar of balance sheet. |
| NII ÷ avg assets | Net interest income ÷ avg total assets | A consistent stand-in for net interest margin (see Section 5). |
| Efficiency ratio | Noninterest expense ÷ revenue | Cents spent to earn $1. Lower means leaner. |
| Fee share | Noninterest income ÷ revenue | How much revenue comes from fees instead of lending. |
| Net charge-off ratio | (Loans written off − recoveries) ÷ avg loans | Actual loan losses. |
| Provision ÷ avg loans | Provision for credit losses ÷ avg loans | Expected losses. It is negative when a bank releases reserves. |
| Reserve coverage | Allowance for credit losses ÷ loans | The cushion already set aside. |
| CET1 ratio | Common equity tier 1 capital ÷ risk-weighted assets | The main regulatory capital ratio. |
| Loan-to-deposit | Loans ÷ deposits | How much of its deposits the bank lends out. |
| P/B and P/TBV | Price ÷ book (or tangible book) value per share | How the market values each dollar of equity. |

**Tangible common equity (TCE)** = shareholders' equity − preferred stock − goodwill − other intangibles.

### Step 5: DuPont breakdown of ROE
ROE = **net margin** (net income to common ÷ revenue) × **asset yield** (revenue ÷ avg assets) × **equity multiplier** (avg assets ÷ avg common equity). The three parts multiply back to ROE exactly, and the code checks this.

| LTM | JPM | BAC | C | WFC | GS | MS |
|---|---|---|---|---|---|---|
| ROE (common) | 18.7% | 11.2% | 9.3% | 13.6% | 19.4% | 19.1% |
| Net margin | 31.8% | 25.6% | 19.2% | 25.2% | 30.6% | 24.8% |
| Asset yield | 4.21% | 3.52% | 3.34% | 4.04% | 3.50% | 5.24% |
| Equity multiplier | 14.0x | 12.5x | 14.5x | 13.4x | 18.2x | 14.7x |

What it shows: banks reach a high ROE through different levers.
- **JPMorgan** keeps the most of each revenue dollar (31.8% net margin) because its costs are low.
- **Morgan Stanley** earns the most revenue per dollar of assets (5.24%). Wealth and asset management earn fees without needing a big balance sheet.
- **Goldman Sachs** uses the most assets per dollar of equity (18.2x).
- **Citigroup's** net margin is held down by credit costs, which take 10.9% of its revenue, against 4.4–6.1% at BAC, WFC and JPM.

### Step 6: SQL peer scorecard (`sql/peer_scorecard.sql`)
All tables are loaded into SQLite (`outputs/bank_peers.db`). SQL then ranks the banks from 1 to 6 on six questions, with equal weights. This gives a relative-strength profile rather than a verdict:

| Question | Measure |
|---|---|
| Profitability | LTM ROTCE (higher is better) |
| Efficiency | LTM efficiency ratio (lower is better) |
| Credit quality | LTM net charge-off ratio (lower is better) |
| Capital | CET1 ratio, Sep 30, 2026 (higher is better) |
| Consistency | Lowest single-year ROTCE, 2021–2025 (higher is better) |
| Funding | Deposit growth, Sep 2025 to Sep 2026 (higher is better) |

- **Average ranks:** MS 2.17, JPM 2.50, GS 3.33, WFC 4.17, BAC 4.17, C 4.67.
- **Universal banks only:** a second table compares JPM, BAC, C and WFC with each other, because GS and MS earn 78–86% of revenue from fees and have much smaller loan books. On that table the order is JPM, WFC, BAC, C.
- **Robustness check** (`outputs/scorecard_sensitivity.csv`): I dropped one question at a time. MS and JPM stay first and second in every version, and their order flips when credit quality or funding is dropped. The ranks below second place move by only a place or two.

### Step 7: Valuation: does the market agree?
Price ÷ tangible book value lines up very closely with ROTCE (**R² = 0.97** across the six banks). The market pays 3.18x tangible book for MS (24.5% ROTCE) and 2.89x for JPM (22.2%), against 1.16x for Citi (10.6%). In other words, banks that earn more on their equity get a higher price for it. Basic finance says the same thing: fair P/TBV ≈ (ROTCE − growth) ÷ (cost of equity − growth).

| Nov 30, 2026 | JPM | BAC | C | WFC | GS | MS |
|---|---|---|---|---|---|---|
| Price | $322.07 | $48.59 | $117.06 | $81.38 | $829.40 | $171.86 |
| Tangible book ÷ share (my calculation) | $111.55 | $29.03 | $101.05 | $44.54 | $349.71 | $53.96 |
| P/TBV | 2.89x | 1.67x | 1.16x | 1.83x | 2.37x | 3.18x |
| P/E (LTM, approx.) | 13.3x | 10.9x | 10.9x | 11.1x | 11.2x | 13.6x |

---

## 4. What each bank does well (all figures from the filings)

**JPMorgan Chase**
- The lowest efficiency ratio of the group: 51.9 cents of cost per $1 of revenue, against 60.5–66.4 cents at the others.
- The highest ROTCE of the four universal banks (22.2%), and the steadiest. It averaged 20.6% over 2021–2025, and its lowest year was 17.1% (2022).
- The highest ROA (1.37%) and the second-highest CET1 ratio (14.0%).

**Bank of America**
- The second-steadiest returns of the six: its lowest-year ROTCE was 13.0%.
- Its efficiency ratio improved every year, from 67.0% (2021) to 61.7% (2025).
- Low loan losses for a large consumer bank (0.45% net charge-offs) and a balanced revenue mix (47% fees).

**Citigroup**
- **Most improved on efficiency:** its efficiency ratio fell from 71.7% (2023) to 60.5% (LTM), now the second-lowest of the six.
- **Returns rising fast:** ROTCE more than doubled, from 4.9% (2023) to 10.6% (LTM).
- **Solid cushions:** CET1 of 12.8%, second-highest among the universal banks, and the largest loan-loss reserve relative to loans (2.45%).
- **Context:** Citi's 2025 10-K describes a multiyear transformation, including fixing the issues in its consent orders with the Federal Reserve and the OCC. It spent about $3.3B on transformation in 2025 and says over 80% of its transformation programs are at or near their target state. It is also selling businesses (Banamex in Mexico, and AO Citibank in Russia, sold Feb 18, 2026). Its returns trail the other banks while this work is under way, and they have been climbing.

**Wells Fargo**
- The lowest loan losses of the universal banks (0.40% net charge-offs).
- The highest bank-reported net interest margin among the four universal banks for 2025 (2.64%).
- Growing again: its 2025 10-K notes the removal of its asset cap in 2025. Loans grew 11.1% and deposits 9.9% in the year to Sep 2026.

**Goldman Sachs**
- The biggest turnaround in returns: ROTCE went from 8.0% (2023) to 21.0% (LTM).
- The fastest loan growth (22.5%) and the second-highest net margin (30.6%).

**Morgan Stanley**
- The highest ROTCE (24.5%) and CET1 ratio (14.9%).
- The fastest deposit growth (18.0%) and the lowest loan losses (0.09%). Fees are 86% of its revenue, and loans are 18.6% of its assets.

**Overall:** JPMorgan comes first or second on the most measures. MS and GS earn returns as high as JPMorgan's with a very different, fee-heavy model. WFC, BAC and Citi are each improving on the measures above.

**Two points of caution in the numbers:**
- **GS:** its LTM provision is negative (−0.53% of loans) because its allowance for credit losses fell from $4.5B (Sep 30, 2025) to $2.1B (Dec 31, 2025). Reserve releases boost profit only once. Its CET1 ratio also moved from 14.3% to 12.4% during 2026.
- **WFC and BAC** hold the thinnest capital ratios (10.0% and 10.9%), though both are above their regulatory minimums as stated in their 10-Qs.

---

## 5. Do my numbers match what the banks report?
Banks publish their own versions of these ratios. Their definitions differ a little from bank to bank, so I used one consistent method for all six and then compared my FY2025 results with each bank's own figures (`data/reported_metrics.csv`).

| FY2025 | My figure | Bank-reported | Why they differ |
|---|---|---|---|
| ROTCE | JPM 20.0, BAC 14.3, C 7.8, WFC 14.8, GS 15.9, MS 21.6 | JPM 20, BAC 14.2, C 7.7, WFC 14.6, GS 16.0, MS 21.6 | All within 0.2 pts. Banks use daily or monthly averages and adjust tangible equity for deferred taxes. |
| Efficiency ratio | JPM 52.4, BAC 61.7, C 64.7, WFC 65.5, GS 64.4, MS 68.4 | JPM 52, BAC 61.65, C 64.7, WFC 66, GS 64.4, MS 68 | Same definition. The banks round some figures. |
| ROA | JPM 1.35, BAC 0.91, C 0.57, WFC 1.05, GS 0.99 | JPM 1.29, BAC 0.89, C 0.54, WFC 1.07, GS 1.0 | Banks average assets daily. I use start and end of year. |
| Net charge-off ratio | JPM 0.69, BAC 0.49, WFC 0.42, GS 0.57 | JPM 0.74, BAC 0.50, WFC 0.43, GS 0.6 | JPM divides by "retained" loans only, a smaller base, so its rate is higher. |
| Net interest margin | NII ÷ total assets: JPM 2.26, BAC 1.80, C 2.39, WFC 2.33 | JPM 2.50, BAC 2.01, C 2.47, WFC 2.64 | Banks divide by interest-earning assets only, on a tax-equivalent basis. My stand-in is lower and does not keep their exact order. |
| CET1, Sep 30, 2026 | all six | identical | Taken from the filings. |
| Tangible book ÷ share, Sep 30, 2026 | JPM 111.55, C 101.05, WFC 44.54, GS 349.71, MS 53.96 | JPM 112.64, C 101.59, WFC 44.46, GS 341.43, MS 53.96 | Deferred-tax adjustments (JPM, C). GS also counts restricted stock units in its share count. |

**What to say in an interview:** quote each bank's own reported number when talking about that bank, and use this project's numbers when comparing banks with each other, because they are calculated the same way for all six.

---

## 6. Likely interview questions and simple answers

- **Why ROTCE and not ROE?** Goodwill from past acquisitions is an accounting number, not capital that can absorb losses. Taking it out makes banks with different acquisition histories comparable. It is also the measure banks report themselves and the one the market prices (R² = 0.97 here).
- **Why does the efficiency ratio matter so much for banks?** A bank's product is money, so costs are its main controllable item. JPM's lead on efficiency explains most of its higher net margin in the DuPont breakdown.
- **Why NII ÷ assets instead of net interest margin?** True NIM divides by average *interest-earning* assets, and banks don't tag that consistently in XBRL. Dividing by total assets is consistent across banks but runs lower than each bank's reported NIM, and the order changes slightly (Section 5). Next step: take average earning assets from each 10-K's average-balance table.
- **Why are GS and MS so different from the others?** Fees are 78–86% of their revenue, against 30–49% at the universal banks, and their loan books are much smaller. That is why there is also a universal-banks-only scorecard.
- **Why were provisions negative in 2021?** Banks built large reserves during the 2020 pandemic and released them in 2021 when the losses didn't come. JPM's allowance, for example, fell from $28.3B to $16.4B.
- **What is CET1, and why the Standardized approach?** CET1 is the highest-quality capital (common equity) divided by risk-weighted assets. Large US banks report two versions. Wells Fargo and Citi state in their filings that Standardized is their binding one. I used Standardized for every bank. MS's XBRL data has only one figure, and its 10-Q confirms it is Standardized.
- **How did you deal with messy SEC data?** Fallback tags for each line item, latest filing wins so restatements are captured, precise values preferred over rounded ones, and 157 automated checks plus two independent cross-checks. That process found real restatements at BAC and WFC.
- **Why equal weights in the scorecard?** They are simple and transparent. Because any weighting is a judgment, I dropped each question in turn to test it. The top two never change.
- **How would you talk about Citi's lower returns?** Use the trend and the context from its filings: ROTCE up from 4.9% to 10.6%, efficiency from 71.7% to 60.5%, a multiyear transformation including its consent-order work, and the sale of non-core businesses. The valuation gap (1.16x tangible book) shows how much of that improvement the market has not yet priced in.
- **What would you add next?** True NIM from the average-balance tables, nonperforming loans, the stress capital buffer from the Fed's stress test, and a P/TBV-vs-ROTCE regression over time.

---

## 7. Simplifications to be upfront about
- **NIM stand-in:** NII ÷ average *total* assets (see Section 5).
- **Tangible equity:** equity − preferred − goodwill − other intangibles, with no deferred-tax adjustment.
  - JPM reports goodwill, mortgage servicing rights and other intangibles on one line, so other intangibles = that line − goodwill − MSRs.
  - Wells Fargo does not tag other intangibles separately, so they are treated as zero.
- **Provision for credit losses** = revenue − noninterest expense − pre-tax income (the income statement identity), so the definition is the same for all six. Citi's line also includes insurance benefits and claims.
- **CET1:** holding-company figure, Standardized approach. Bank of America and Citigroup do not XBRL-tag capital ratios in their 10-Qs, so their Sep 30, 2026 figures (10.9% and 12.77%) were copied from the 10-Q text. The quotes are in `data/manual_capital_ratios.csv`.
- **Loans:** each bank's total loans before the allowance. For MS this is loans held for investment plus held for sale. MS's own MD&A total ($328.4B) also counts loans held at fair value, which I exclude ($315.0B).
- **Averages:** LTM averages use only the Sep 2025 and Sep 2026 balances (two points), and annual averages use the start and end of each year. Banks use daily averages, hence the small ROA gaps in Section 5. One small mismatch remains: BAC's Dec 2022 equity was not restated when its 2023 equity was, which affects its 2023 averages by about 0.3%.
- **P/E** uses LTM net income to common ÷ period-end shares, not diluted weighted-average shares, so it is approximate.

## 8. How the work was verified
- **157 of 157 validation checks pass** (`outputs/validation_checks.csv`).
- **810 of 810 dollar amounts found in the filings:** every dollar amount used was searched for in the human-readable text of the filing it came from, and all 810 were found. 806 appear exactly as written. BAC reports intangibles in billions, so its 4 intangibles figures were matched in that form.
- **514 of 514 overlapping numbers match the SEC company-facts API** (`outputs/crosscheck_companyfacts.csv`).
- **Independent recalculation:** a separately written script recalculated the headline LTM ratios (ROTCE, ROE, ROA, efficiency, NII ÷ assets, charge-off ratio, P/TBV, P/E), and the results match exactly.
- **Bank-reported figures:** my ratios were compared with each bank's own (Section 5). All six CET1 ratios match the filings.
- **LTM basis:** both nine-month figures come from the same Q3 2026 10-Q, so restatements cannot mix accounting bases.
- **DuPont check:** the three parts multiply back to ROE exactly for every bank and period.
- **Clean re-run:** the whole pipeline and the notebook re-run from the saved data with no errors.

## 9. How to update it
1. Add the new 10-Q or 10-K accession numbers to `data/filings.json` and run `python src/extract_sec.py`.
2. Change the period labels at the top of `src/bank_peer_analysis.py` (`FLOW_PERIODS`, `STOCK_DATES`, `LTM`).
3. Update `data/prices.csv`, then run `python src/bank_peer_analysis.py`.

## 10. Resume bullets (real results only)
- Built a Python (pandas) pipeline that parses 42 SEC 10-K/10-Q XBRL filings for 6 large US banks (JPM, BAC, C, WFC, GS, MS), turning 116,801 raw facts into 970 validated line items with a filing-level source for every number (FY2021–FY2025 and LTM Sep 2026).
- Designed 157 automated data-quality checks (accounting identities, restatement and XBRL tag-change detection) that caught restated financials at two banks; cross-checked 514 values against the SEC company-facts API with zero mismatches.
- Computed bank KPIs (ROTCE, ROA, efficiency ratio, net charge-offs, CET1, P/TBV) and a 3-factor DuPont ROE breakdown, reconciled them to each bank's reported figures (ROTCE within 0.2 pts), and built a SQL window-function peer scorecard with a sensitivity test.
- Showed that price-to-tangible-book tracks ROTCE across the peer group (R² = 0.97); presented the findings in 7 charts, a Jupyter notebook and an Excel workbook.
