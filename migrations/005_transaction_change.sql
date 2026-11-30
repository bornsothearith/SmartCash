-- SCG-157: one entry can hold the amount paid and the change received back,
-- e.g. pay $2.00 and get 2,000 KHR change. Spent = paid - change (both in USD).

ALTER TABLE transactions
    ADD COLUMN change_amount   NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (change_amount >= 0),
    ADD COLUMN change_currency TEXT CHECK (change_currency IN ('USD', 'KHR')),
    ADD CONSTRAINT transactions_change_has_currency
        CHECK (change_amount = 0 OR change_currency IS NOT NULL);
