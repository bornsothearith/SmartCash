# SmartCash diary export format

Use UTF-8 CSV with one transaction per row.

| Column | Required | Accepted values |
| --- | --- | --- |
| `tx_date` | Yes | `YYYY-MM-DD` or the format selected during import |
| `tx_type` | Yes | `income`, `expense` |
| `amount` | Yes | Number greater than 0 |
| `currency` | Yes | `USD`, `KHR` |
| `category` | Yes | A category offered by SmartCash |
| `payment_method` | Yes | `Cash`, `Mobile banking / QR`, `Card`, `Other` |
| `note` | No | Maximum 200 characters |
| `is_demo` | No | `0` for diary data, `1` for synthetic/demo data |

Example:

```csv
tx_date,tx_type,amount,currency,category,payment_method,note,is_demo
2026-11-29,expense,2.50,USD,Food & drinks,Cash,lunch,0
```

Do not include names, email addresses, phone numbers, passwords, bank-account numbers
or other direct identifiers. The app maps common Google Form headings to these fields,
but the standard headers above are preferred when volunteers create a CSV themselves.

