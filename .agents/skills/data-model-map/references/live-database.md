# Reading a live database

Optional. Use it only when the user asks for it or when the schema files cannot answer the
question. These commands were written from each engine's documented catalog; run them in the
user's own environment and report what was actually returned.

## Rules

- Read catalog metadata only: tables, columns, keys, constraints, indexes. Never select rows
  from application tables, and never run a statement that writes.
- Use a development or test database through a read-only account that the user supplies.
  Read a production catalog only when the user explicitly says so.
- The user provides the connection through their own environment: a variable, a service
  file, or a client profile. Do not ask for a secret in chat, and do not write a connection
  string or secret to any file, command history note, or report.
- If no client or account is available, say so and continue from the schema files.

## Preferred: a schema-only dump

A dump without data produces DDL that `extract_data_model.py` reads like any migration. Write
it to a temporary folder outside the repository, or to a path the user names.

| Engine | Command |
| --- | --- |
| PostgreSQL | `pg_dump --schema-only --no-owner --no-privileges "$DATABASE_URL"` |
| MySQL, MariaDB | `mysqldump --no-data --skip-comments --single-transaction <database>` |
| SQLite | `sqlite3 <file> .schema` |
| SQL Server | Generate scripts for schema only, or use the catalog queries below |

## Catalog queries

PostgreSQL, MySQL, MariaDB, and SQL Server (standard information schema):

```sql
SELECT kcu.table_name, kcu.column_name, kcu.constraint_name, kcu.ordinal_position
FROM information_schema.table_constraints tc
JOIN information_schema.key_column_usage kcu
  ON kcu.constraint_name = tc.constraint_name AND kcu.table_schema = tc.table_schema
WHERE tc.constraint_type = 'FOREIGN KEY'
ORDER BY kcu.table_name, kcu.constraint_name, kcu.ordinal_position;
```

The referenced table and columns come from `information_schema.referential_constraints`
joined to the unique constraint it names; MySQL and MariaDB also expose them directly as
`referenced_table_name` and `referenced_column_name` in `key_column_usage`.

SQLite, per table: `PRAGMA foreign_key_list(<table>);` and `PRAGMA index_list(<table>);`

Oracle: `ALL_CONSTRAINTS` with `constraint_type = 'R'`, joined to `ALL_CONS_COLUMNS` on the
constraint name and on `r_constraint_name` for the referenced side.

## Using the result

Record relations read from the catalog as `constraint` evidence with the source written as
the database and schema name, not a file. Report where the live catalog and the migration
files disagree; that difference is a finding of its own.
