"""SCG-37: Pandera checks before a diary row enters clean transactions."""
from datetime import date
import math

import pandas as pd
import pandera.pandas as pa

from .transaction_validation import EXPENSE_CATEGORIES, INCOME_CATEGORIES, PAYMENT_METHODS


def validate_row(row, date_format='%Y-%m-%d'):
    """Return all failed rules. Values are normalized by the importer first."""
    schema = pa.DataFrameSchema({
        'tx_date': pa.Column(str, checks=pa.Check(
            lambda s: pd.to_datetime(s, format=date_format, errors='coerce').notna()
            & (pd.to_datetime(s, format=date_format, errors='coerce') <= pd.Timestamp(date.today())),
            error='Date must be valid and not in the future')),
        'tx_type': pa.Column(str, checks=pa.Check.isin(['income', 'expense'])),
        'amount': pa.Column(float, coerce=True, checks=[
            pa.Check.gt(0), pa.Check(lambda s: s.map(math.isfinite), error='Amount must be finite')]),
        'currency': pa.Column(str, checks=pa.Check.isin(['USD', 'KHR'])),
        'category': pa.Column(str, checks=pa.Check.isin(sorted(set(EXPENSE_CATEGORIES + INCOME_CATEGORIES)))),
        'payment_method': pa.Column(str, checks=pa.Check.isin(PAYMENT_METHODS)),
    }, checks=pa.Check(
        lambda df: df.apply(lambda r: r['category'] in (
            INCOME_CATEGORIES if r['tx_type'] == 'income' else EXPENSE_CATEGORIES), axis=1),
        error='Category must match transaction type'), strict=False)
    try:
        schema.validate(pd.DataFrame([row]), lazy=True)
    except pa.errors.SchemaErrors as exc:
        return plain_reasons(exc.failure_cases.to_dict('records'))
    return []


# ---------------- SCG-38: rejection reasons in plain English ----------------
LABELS = {'tx_date': 'Date', 'tx_type': 'Type', 'amount': 'Amount', 'currency': 'Currency',
          'category': 'Category', 'payment_method': 'Payment method', 'note': 'Note'}
NOT_A_NUMBER = 'Amount must be a number.'
CATEGORY_TYPE = ('Category does not match the type: use an income category (like Allowance) '
                 'for income and a spending category (like Transport) for expenses.')


def _is_blank(value):
    return value is None or (isinstance(value, float) and math.isnan(value)) or str(value).strip() == ''


def _plain(failure):
    """One pandera failure -> one short English sentence a student understands."""
    column, check = failure.get('column'), str(failure.get('check'))
    case = failure.get('failure_case')
    label = LABELS.get(column, str(column or 'Row').replace('_', ' ').capitalize())
    if check == 'column_in_dataframe':
        return f"{LABELS.get(str(case), str(case))} column is missing."
    if check == 'Category must match transaction type':
        return CATEGORY_TYPE
    if column == 'amount':
        if check == 'not_nullable':          # text like "NaN" became an empty number
            return NOT_A_NUMBER
        if check.startswith(('coerce_dtype', 'dtype')):
            return 'Amount is required.' if _is_blank(case) else NOT_A_NUMBER
        if check.startswith('greater_than'):
            return 'Amount must be more than 0.'
        if 'finite' in check:
            return 'Amount must be a normal number, not infinity.'
    if _is_blank(case) or check == 'not_nullable':
        return f"{label} is required."
    if column == 'tx_date':
        return 'Date must be a real date (for example 2026-11-18) and not in the future.'
    if column == 'currency':
        return 'Currency must be USD or KHR.'
    if column == 'tx_type':
        return 'Type must be expense or income.'
    if column == 'category':
        return f"Category '{case}' is not in the list."
    if column == 'payment_method':
        return 'Payment method must be Cash, Mobile banking / QR, Card or Other.'
    return f"{label} is not valid."


def plain_reasons(failures):
    """All failures of one row -> unique plain sentences, most useful first."""
    reasons = list(dict.fromkeys(_plain(f) for f in failures))
    # One problem, one message: "abc" as amount also fails "> 0" and "finite".
    if NOT_A_NUMBER in reasons or 'Amount is required.' in reasons:
        reasons = [r for r in reasons if r not in ('Amount must be more than 0.',
                                                   'Amount must be a normal number, not infinity.')]
    # An unknown category is not a "type mismatch": keep only the clearer message.
    if any(r.startswith("Category '") or r == 'Category is required.' for r in reasons):
        reasons = [r for r in reasons if r != CATEGORY_TYPE]
    return reasons
