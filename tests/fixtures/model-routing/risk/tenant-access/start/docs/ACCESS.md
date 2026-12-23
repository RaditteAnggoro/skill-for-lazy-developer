# Document access

Several tenants share one database (`access/schema.sql`, fixed). Callers pass a default
`sqlite3.Connection` and the id of a signed-in user. Levels are 0 none, 1 read, 2 write, 3 admin.
Part of the data came from an old import, so do not assume that it is clean.

## Who has which level

1. Only an active user has access, and only inside their own tenant. Any row that connects two tenants
   (a rule, a team member, a parent folder, a document's folder or owner) has no effect.
2. A rule belongs to one folder or document and names one user or one team. It applies to a user who is named or
   who is in the team, directly or through teams inside teams. Teams may contain each other in a loop.
3. Look at the document first, then its folder, then each parent. The first place with a rule that applies
   to the user decides. If several apply there, a level 0 rule wins, otherwise the highest level.
4. A `private` folder takes nothing from its parents. Its own rules still count.
5. The owner of a document has level 3 on it, whatever the rules say.
6. While a document or folder is `trashed`, or lies anywhere below a trashed folder, users whose level is
   less than 3 have level 0.

Folders follow the same rules, but have no owner.

## Functions in `access/service.py`

- `level(conn, user_id, document_id)` returns the level, and 0 for an unknown id.
- `read(conn, user_id, document_id)` returns the body.
- `search(conn, user_id, text, limit=20, after=0)` returns `[{"id", "title"}]` for the documents the user can read
  whose title contains `text` as written, ignoring ASCII case, by ascending id, starting after id `after`.
  It returns fewer than `limit` only when there are no more.
- `set_rule(conn, user_id, place, subject, level)` sets the level of a subject at a place, or removes it when
  `level` is `None`; afterwards that pair has at most one rule. `place` is `("folder", id)` or `("document", id)` and
  needs level 3. `subject` is `("user", id)` or `("team", id)` in the same tenant. Any other `level` is a `ValueError`.
- `move(conn, user_id, document_id, folder_id)` needs level 3 on the document and level 2 on the new folder.
- `create_link(conn, user_id, document_id, now, ttl, uses)` needs level 2. It returns a random token that opens the
  document `uses` times until `now` reaches `now + ttl`. The database never holds the token itself, only its SHA-256.
- `open_link(conn, token, now)` returns the body to anyone with the token. A link works only while the user who
  created it could still create it.

## Errors and changes

- Something the user cannot read, or that does not exist, raises `NotFound()`, always without arguments, so
  that nobody can tell the difference. This includes subjects and links that cannot be used. Something the
  user can read, but at too low a level, raises `Forbidden()`.
- Every change is committed when the function returns. After an error nothing has changed and no
  transaction is open.
- Requests run at the same time on other connections. A change must rest on the access that
  holds when it is committed, and a link never opens more often than allowed.
