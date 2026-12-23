# Replacing `item.price`

`shop/schema.sql` is the live schema. The text column `item.price` is replaced by `item.amount`, an integer
in the smallest unit of the currency, and `item.currency`, its code. Version 1 of the shop knows only `price`, version 2 only
`amount` and `currency`. Both run side by side for weeks and write to `item` with plain SQL on their own default connections, so the
database itself must keep the columns in step. Neither version can be changed.

`shop/migrate.py` runs the change on a default `sqlite3.Connection` while the shop is in use:

- `expand(conn)` adds the two columns and whatever keeps them in step. From then on both versions can write.
- `backfill(conn, limit)` handles up to `limit` existing rows in one short transaction and returns how many it handled,
  so 0 means that nothing is left. It is called until then.
- `contract(conn)` runs once version 1 is gone. It removes `price` and everything that only the change needed. While a
  price is not converted or an issue is open, it raises `RuntimeError` and changes nothing.

Each function can be killed at any moment and called again, also after it has finished. Everything not mentioned here
works as before at every moment, for example `price_list` and `item_log`.

## Prices

A price is written like `12.50 EUR`, `-0.05 EUR`, `1200 JPY`, or `1.250 KWD`. The table `currency` lists the known codes and
their number of decimals (0, 2, or 3). A price text is valid only if it is exactly how its amount is written: no extra zeros, spaces, or signs. The absolute
amount is below 1000000000000. No price at all is `NULL` in every column.

## While both versions run

1. Once a write is committed, the other version sees it in its own columns. This covers inserts and updates, in either direction.
2. Version 1 can store any text and is never refused. If the text is not a valid price, `amount` and `currency` are `NULL` and
   `item_issue(item_id, price)` holds one row for the item. The row goes away as soon as the item has a valid price, no price, or is
   deleted. `backfill` treats old prices the same way.
3. A write of version 2 fails with `sqlite3.IntegrityError` when only one of the two columns would be set, the currency is unknown,
   or the amount is not an integer in the allowed range. This stays so after `contract`.
4. `item_log` gets one row for every change of a price, whichever version makes it, including the first price of a new item. The migration
   itself changes no price. After `contract` it still records the same texts.
