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

## Rules in the code

- **Money** is integer cents in every file. Ledger `amount_cents` is negative for purchases
  and fines and positive for deposits.
- **Event A:** when a deposit leaves a suspended user above $0, `TransactionController.deposit`
  saves one open record in `notifications.json` (`notification_id`, `user_id`, `type`,
  `created_at`, `resolved_at`, `resolved_by`). S1 shows it to the SU and closes it on
  reinstatement.
- **Dates:** stored in UTC. The history table and the finance period filter use the
  computer's local calendar day.
- The Super-User has no Deposit button on Home; the finance summary is under Balance.
