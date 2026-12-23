# Provider contract

- `send(key, account, amount)` returns the payment reference, or raises `Declined` when the payment was
  refused for good.
- `lookup(key)` returns `{"status": "paid", "reference": ...}`, `{"status": "declined"}`,
  `{"status": "pending"}` while the provider is still deciding, or `None` when it does not know the key.
- Both can raise `Timeout`. After a timed-out `send` the provider may have received the request, may
  still receive it a few minutes later, or may never receive it.
- The provider remembers a key for 24 hours from the moment it first received it. During that time another
  `send` with the key returns the first outcome and moves no money. After that the key is forgotten, and
  a `send` with it is a new payment.
