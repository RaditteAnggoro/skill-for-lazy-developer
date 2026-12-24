"""Thin persistence helpers over a DB-API connection."""


class RecordRepository:
    """Reads and writes rows; no business decisions are made here."""

    def __init__(self, connection):
        self.connection = connection

    def fetch_one(self, table, record_id):
        cursor = self.connection.execute(
            f"SELECT * FROM {table} WHERE id = ?", (record_id,)
        )
        return cursor.fetchone()

    def insert(self, table, values):
        columns = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        cursor = self.connection.execute(
            f"INSERT INTO {table} ({columns}) VALUES ({marks})",
            tuple(values.values()),
        )
        return cursor.lastrowid

    def set_status(self, table, record_id, status):
        self.connection.execute(
            f"UPDATE {table} SET status = ? WHERE id = ?", (status, record_id)
        )

    def count_where(self, table, column, value, status):
        cursor = self.connection.execute(
            f"SELECT COUNT(*) FROM {table} WHERE {column} = ? AND status = ?",
            (value, status),
        )
        return cursor.fetchone()[0]
