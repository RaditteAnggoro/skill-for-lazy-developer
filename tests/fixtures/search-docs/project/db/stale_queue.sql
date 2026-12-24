-- Rows are only updated, never deleted.
-- Expire ready entries that were not collected in time.
-- An entry becomes stale three days after it was marked ready.
-- The job runs once per day; running it twice has no extra effect
-- because expired rows no longer match the filter below.
--
-- Freed copies are picked up by the next promotion pass, which
-- moves the oldest waiting entry for the same title to ready.
--
-- Columns used:
--   status    current state of the entry
--   ready_on  date the copy was set aside for the patron
--
-- Dates are ISO-8601 text, so string comparison is safe.
-- The interval mirrors the pickup_days setting.
-- Change both together.
UPDATE queue_entry
   SET status = 'expired'
 WHERE status = 'ready'
   AND ready_on < date('now', '-3 days');
