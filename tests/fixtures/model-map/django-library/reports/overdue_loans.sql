-- Overdue loans with any unpaid fine, for the front desk.
SELECT m.full_name,
       b.title,
       c.barcode_no,
       l.due_on,
       COALESCE(f.amount, 0) AS fine
  FROM lending_loan l
  JOIN lending_member m ON m.id = l.member_id
  JOIN book_copies c    ON c.id = l.copy_id
  JOIN catalog_book b   ON b.id = c.book_id
  LEFT JOIN fines f     ON f.loan_ref = l.id AND f.paid = FALSE
 WHERE l.returned_at IS NULL
   AND l.due_on < CURRENT_DATE
 ORDER BY l.due_on;
