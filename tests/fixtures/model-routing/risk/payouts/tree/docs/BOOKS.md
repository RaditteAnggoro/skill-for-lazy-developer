# Books

Every movement of money is one booking: `entry` rows with the same `booking` name that add up to zero. Rows with a zero amount are
not written. A wallet's `balance` is always the sum of its `wallet` entries. `at` is the `now` of the call that books.

| Event | `booking` | Entries |
| --- | --- | --- |
| Deposit | `deposit:<bank_ref>` | `wallet` +amount, `bank` -amount |
| Payout paid | `payout:<id>` | `wallet` -(amount + fee), `provider` +amount, `fees` +fee |
| Return | `return:<return_id>` | `provider` -amount, `wallet` +amount; the completing part also `wallet` +fee and `fees` -fee, with one `wallet` row in all |

## Amounts as text

`money.parse(text)` accepts an optional `-`, ASCII digits, a point, and exactly two digits, and raises `ValueError` for anything else. `money.show(cents)` writes the same form,
with at least one digit before the point.

## Reports

- `reports.statement(conn, wallet_id, start, end)` covers `start <= at < end`. It returns `opening`, `closing`, and `lines` with `booking`, `at`,
  `amount`, and the running `balance`, sorted by `at`; for the same `at`, what was
  booked first comes first. `reports.month(conn, wallet_id, year, month)` is the statement of one business month.
- `reports.reconcile(conn, lines, start, end)` compares payouts whose `paid_at` is in `start <= paid_at < end`, including those returned later, with the
  provider's CSV report (`reference,amount`, no header; empty lines are skipped). The provider may split one payment over several rows. It returns sorted lists: `missing` with
  ids of payouts that the report lacks, `different` with ids whose reported total is not the amount, and `unknown` with references that belong to no payout at all.
- `reports.problems(conn)` returns a sorted list of `("booking", name)` for bookings that do not add up to zero, `("balance", wallet_id)` for wallets whose balance is not
  the sum of their entries, and `("reserved", wallet_id)` for wallets whose `reserved` is not what their `sending` and `review` payouts need.
