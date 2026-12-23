# Payouts

Customers hold money in wallets and send it to bank accounts. All amounts are `int` cents, all times are Unix
times in whole seconds, and `conn` is a default `sqlite3.Connection` to a database file built from
`payouts/schema.sql`. The business day and month follow local time, which is UTC+7 all year. See also
[FEES.md](FEES.md), [GATEWAY.md](GATEWAY.md), and [BOOKS.md](BOOKS.md).

Every function commits its work before it returns. When it raises, it has changed nothing (except `run`, which keeps the
payouts it already dealt with) and leaves no transaction open. Any function can run at the same time as any other on another connection.

## Requests: `requests.create(conn, wallet_id, client_key, account, amount, now)`

- Returns the id of a payout in state `new`. The amount is a positive `int`, otherwise `ValueError`. An unknown wallet
  is a `LookupError`.
- Clients repeat a request when they get no answer. The same `client_key` in the same wallet always returns the first payout, and
  `Conflict` if the account or the amount differs. Different wallets may use the same key.
- The payouts that a wallet creates on one business day may not add up to more than its `daily_limit`, fees not counted. Failed payouts
  do not count. `NULL` means no limit. Beyond it, `LimitExceeded`.
- The fee is set at creation.

## Sending: `runner.run(conn, gateway, now)`

A scheduler calls it every few minutes. **Never pay a payout twice, and never lose one.** The process can be killed at any
moment, and a slow run can overlap with the next one. The following run carries on from what was committed.

1. A run first deals with payouts that are already `sending`, then with `new` ones, each in `id` order.
2. A `new` payout starts only when the wallet's `balance - reserved` covers `amount + fee`. If it does not, it stays `new`, and later
   `new` payouts of the same wallet wait behind it in this run. Other wallets are not affected.
3. Starting sets `sending` and `sent_at` and reserves `amount + fee`. Once the provider pays, the payout is `paid` with
   `paid_at` and the provider's `reference`, the reservation ends, and the payment is booked. When the provider declines, it is `failed`,
   the reservation ends, and nothing is booked.
4. While the outcome is unknown the payout stays `sending` and its money stays reserved. Send it again only when that cannot lead
   to a second payment. If nobody can tell any more whether it was paid, it becomes `review`, still reserved, and later runs leave it alone.
5. The provider is slow. Other connections must be able to write to the database during every gateway call.
6. An unexpected exception from the gateway reaches the caller.

`runner.resolve(conn, payout_id, now, reference=None)` is for a payout in `review`: with a reference it becomes `paid`, without one `failed`.
For any other state it raises `ValueError`.

## Returns: `returns.book(conn, return_id, payout_id, amount, now)`

A bank can send a paid payout back, in one or several parts. The parts never add up to more than the payout's amount, otherwise
`ValueError`, as for a payout that was not paid or an amount that is not positive. The part that completes the amount makes the payout `returned` and also gives back
its fee. The bank may report a `return_id` again: with the same payout and amount nothing happens, otherwise `Conflict`.

## Deposits: `deposits.import_file(conn, lines, now)`

`lines` is a CSV file without header: `bank_ref,wallet_id,amount`, for example `B-17,4,"250.00"`. Empty lines are skipped. The whole file is
booked or, if any line is wrong, nothing. A `bank_ref` that is already booked, or appears twice in the file, counts once if wallet and
amount are the same and is a `Conflict` otherwise. Any other problem is a `ValueError`. Returns the number of new deposits.
