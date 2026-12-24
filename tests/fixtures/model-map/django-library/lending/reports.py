from django.db import connection

COPIES_PER_GENRE = """
    SELECT g.name, COUNT(c.id) AS copies
      FROM catalog_genre g
      JOIN book_copies c ON c.shelf_code = g.shelf_code
     WHERE c.withdrawn = %s
     GROUP BY g.name
     ORDER BY g.name
"""


def copies_per_genre():
    with connection.cursor() as cursor:
        cursor.execute(COPIES_PER_GENRE, [False])
        return [{"genre": name, "copies": copies} for name, copies in cursor.fetchall()]
