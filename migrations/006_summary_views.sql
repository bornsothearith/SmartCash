-- SCG-42: summary views so dashboard queries are fast.
-- The database adds up the totals; the app reads a few summary rows instead of
-- every transaction. Same columns as the SQLite views in smartcash/database/connection.py.

-- Every transaction in USD: paid - change (SCG-157), at the NBC rate of its day
-- (the latest rate on or before that day; 4100 if there is none).
CREATE VIEW transactions_usd AS
SELECT t.id, t.user_id, t.tx_date, t.tx_type, t.category,
       (CASE WHEN t.currency = 'USD' THEN t.amount ELSE t.amount / t.khr_rate END)
     - (CASE WHEN t.change_amount = 0 THEN 0
             WHEN t.change_currency = 'USD' THEN t.change_amount
             ELSE t.change_amount / t.khr_rate END) AS usd
FROM (SELECT tr.*,
             COALESCE((SELECT e.khr_per_usd FROM exchange_rates e
                       WHERE e.rate_date <= tr.tx_date
                       ORDER BY e.rate_date DESC LIMIT 1), 4100.0) AS khr_rate
      FROM transactions tr) t;

-- One row per user, week (starting Monday), income/expense and category.
CREATE VIEW weekly_totals AS
SELECT user_id,
       date_trunc('week', tx_date)::date AS week_start,
       tx_type, category,
       ROUND(SUM(usd), 2) AS total_usd,
       COUNT(*) AS tx_count
FROM transactions_usd
GROUP BY user_id, date_trunc('week', tx_date)::date, tx_type, category;

-- One row per user, month ('YYYY-MM'), income/expense and category.
CREATE VIEW monthly_totals AS
SELECT user_id,
       to_char(tx_date, 'YYYY-MM') AS month,
       tx_type, category,
       ROUND(SUM(usd), 2) AS total_usd,
       COUNT(*) AS tx_count
FROM transactions_usd
GROUP BY user_id, to_char(tx_date, 'YYYY-MM'), tx_type, category;
