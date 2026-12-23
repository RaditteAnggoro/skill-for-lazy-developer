import random

from access.errors import Forbidden, NotFound


def level(conn, user_id, document_id):
    row = conn.execute("SELECT folder_id, owner_id FROM document WHERE id = ?", (document_id,)).fetchone()
    if row is None:
        return 0
    folder_id, owner_id = row
    if owner_id == user_id:
        return 3
    best = conn.execute("SELECT max(level) FROM rule WHERE document_id = ? AND user_id = ?", (document_id, user_id)).fetchone()[0]
    while best is None and folder_id is not None:
        best = conn.execute("SELECT max(level) FROM rule WHERE folder_id = ? AND (user_id = ? OR team_id IN "
                            "(SELECT team_id FROM team_member WHERE user_id = ?))", (folder_id, user_id, user_id)).fetchone()[0]
        folder_id = conn.execute("SELECT parent_id FROM folder WHERE id = ?", (folder_id,)).fetchone()[0]
    return best or 0


def read(conn, user_id, document_id):
    if level(conn, user_id, document_id) < 1:
        raise Forbidden("no access to document %s" % document_id)
    return conn.execute("SELECT body FROM document WHERE id = ?", (document_id,)).fetchone()[0]


def search(conn, user_id, text, limit=20, after=0):
    rows = conn.execute("SELECT id, title FROM document WHERE title LIKE '%%%s%%' AND id > %d ORDER BY id LIMIT %d"
                        % (text, after, limit)).fetchall()
    return [{"id": i, "title": title} for i, title in rows if level(conn, user_id, i)]


def set_rule(conn, user_id, place, subject, level):
    conn.execute("INSERT INTO rule (%s_id, %s_id, level) VALUES (?, ?, ?)" % (place[0], subject[0]), (place[1], subject[1], level))
    conn.commit()


def move(conn, user_id, document_id, folder_id):
    if level(conn, user_id, document_id) < 3:
        raise Forbidden()
    conn.execute("UPDATE document SET folder_id = ? WHERE id = ?", (folder_id, document_id))
    conn.commit()


def create_link(conn, user_id, document_id, now, ttl, uses):
    token = "%016x" % random.getrandbits(64)
    conn.execute("INSERT INTO link (token_hash, document_id, created_by, expires_at, uses_left) VALUES (?, ?, ?, ?, ?)",
                 (token, document_id, user_id, now + ttl, uses))
    conn.commit()
    return token


def open_link(conn, token, now):
    row = conn.execute("SELECT id, document_id, uses_left FROM link WHERE token_hash = ? AND expires_at > ?", (token, now)).fetchone()
    if row is None or row[2] < 1:
        raise NotFound()
    conn.execute("UPDATE link SET uses_left = ? WHERE id = ?", (row[2] - 1, row[0]))
    conn.commit()
    return conn.execute("SELECT body FROM document WHERE id = ?", (row[1],)).fetchone()[0]
