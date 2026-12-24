-- Read-only; safe to run at any time.
-- Accounts that currently owe money, largest first.
-- Only ledger rows still marked open are summed.
-- Amounts are decimal text and are cast for ordering.
SELECT p.id,
       p.email,
       p.tier,
       COUNT(l.id)                    AS entry_count,
       SUM(CAST(l.amount AS NUMERIC)) AS total_open,
       MIN(r.due_on)                  AS oldest_due_on
  FROM patron p
  JOIN ledger_entry l
    ON l.patron_id = p.id
  LEFT JOIN circulation_record r
    ON r.id = l.record_id
 WHERE l.status = 'open'
 GROUP BY p.id, p.email, p.tier
HAVING total_open > 0
 ORDER BY total_open DESC,
          oldest_due_on ASC;
