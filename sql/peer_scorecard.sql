-- Peer scorecard: a relative-strength profile of the six banks on six simple questions, using SQL window functions.
-- Tables loaded by src/bank_peer_analysis.py: banks, financials, ratios, valuation.
-- A rank of 1 is best. Overall rank = the average of the six ranks (equal weights).
--
--   1. Profitability  - LTM return on tangible common equity (ROTCE), higher is better
--   2. Efficiency     - LTM efficiency ratio (costs / revenue), lower is better
--   3. Credit quality - LTM net charge-offs / average loans, lower is better
--   4. Capital        - CET1 ratio at Sep 30, 2026 (Standardized), higher is better
--   5. Consistency    - lowest single-year ROTCE in FY2021-FY2025, higher is better
--   6. Funding        - deposit growth, Sep 2025 to Sep 2026, higher is better

DROP TABLE IF EXISTS scorecard;
CREATE TABLE scorecard AS
WITH ltm AS (
    SELECT * FROM ratios WHERE period = 'LTM Sep-26'
),
consistency AS (
    SELECT bank, MIN(rotce) AS lowest_year_rotce, AVG(rotce) AS avg_rotce_5y
    FROM ratios
    WHERE period IN ('2021', '2022', '2023', '2024', '2025')
    GROUP BY bank
),
ranked AS (
    SELECT l.bank, b.name, b.model,
           l.rotce, l.efficiency_ratio, l.nco_ratio, l.cet1_ratio, c.lowest_year_rotce, l.deposit_growth,
           RANK() OVER (ORDER BY l.rotce DESC)            AS rank_profitability,
           RANK() OVER (ORDER BY l.efficiency_ratio ASC)  AS rank_efficiency,
           RANK() OVER (ORDER BY l.nco_ratio ASC)         AS rank_credit,
           RANK() OVER (ORDER BY l.cet1_ratio DESC)       AS rank_capital,
           RANK() OVER (ORDER BY c.lowest_year_rotce DESC) AS rank_consistency,
           RANK() OVER (ORDER BY l.deposit_growth DESC)   AS rank_funding
    FROM ltm l
    JOIN banks b USING (bank)
    JOIN consistency c USING (bank)
)
SELECT *,
       ROUND((rank_profitability + rank_efficiency + rank_credit + rank_capital
              + rank_consistency + rank_funding) / 6.0, 2) AS average_rank,
       RANK() OVER (ORDER BY (rank_profitability + rank_efficiency + rank_credit + rank_capital
                              + rank_consistency + rank_funding)) AS overall_rank
FROM ranked;

-- Same scorecard for the four universal banks only (JPM, BAC, C, WFC). GS and MS earn 78-86% of revenue from fees
-- and hold much smaller loan books, so comparing their loan losses with the universal banks is not like-for-like.
DROP TABLE IF EXISTS scorecard_universal;
CREATE TABLE scorecard_universal AS
WITH ltm AS (
    SELECT r.* FROM ratios r JOIN banks b USING (bank)
    WHERE r.period = 'LTM Sep-26' AND b.model = 'Universal bank'
),
consistency AS (
    SELECT bank, MIN(rotce) AS lowest_year_rotce
    FROM ratios
    WHERE period IN ('2021', '2022', '2023', '2024', '2025')
    GROUP BY bank
),
ranked AS (
    SELECT l.bank, b.name,
           l.rotce, l.efficiency_ratio, l.nco_ratio, l.cet1_ratio, c.lowest_year_rotce, l.deposit_growth,
           RANK() OVER (ORDER BY l.rotce DESC)            AS rank_profitability,
           RANK() OVER (ORDER BY l.efficiency_ratio ASC)  AS rank_efficiency,
           RANK() OVER (ORDER BY l.nco_ratio ASC)         AS rank_credit,
           RANK() OVER (ORDER BY l.cet1_ratio DESC)       AS rank_capital,
           RANK() OVER (ORDER BY c.lowest_year_rotce DESC) AS rank_consistency,
           RANK() OVER (ORDER BY l.deposit_growth DESC)   AS rank_funding
    FROM ltm l
    JOIN banks b USING (bank)
    JOIN consistency c USING (bank)
)
SELECT *,
       ROUND((rank_profitability + rank_efficiency + rank_credit + rank_capital
              + rank_consistency + rank_funding) / 6.0, 2) AS average_rank,
       RANK() OVER (ORDER BY (rank_profitability + rank_efficiency + rank_credit + rank_capital
                              + rank_consistency + rank_funding)) AS overall_rank
FROM ranked;
