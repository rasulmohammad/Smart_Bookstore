# S3: Transaction, Deposit & Financial Processing (Dair)

Owner: Dair. Folder: `src/smart_bookstore/transactions`. See the repo root `AGENTS.md` for
the shared rules and the cross-subsystem calls. Use these exact class and method names.

## Classes and methods

| Class | Methods |
|---|---|
| TransactionService | `purchase_book(user, book)`, `apply_discount(user, price)`, `apply_overdraft_fine(user)` |
| DepositService | `deposit(user, amount)`, `validate_amount(amount)` |
| OrderHistory | `add_order(order)`, `get_orders(user_id)`, `has_purchased(user_id, book_id)` |
| Ledger | `record_entry(user_id, type, amount)`, `get_entries(period)` |
| FinanceReport | `build_summary(period)`, `total_revenue()`, `total_fines()` |

## Open decisions (issues labeled `decision`)

- **Money unit:** Book uses `price_cents`. The Ledger `amount` and Order History need the
  same unit so `FinanceReport` and `TierPolicy` totals are correct. Order History also needs
  an `amount` column, or S1 totals the Ledger purchase entries instead.
