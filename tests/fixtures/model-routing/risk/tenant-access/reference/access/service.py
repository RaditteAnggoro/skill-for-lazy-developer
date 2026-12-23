from contextlib import contextmanager
import hashlib
import secrets

from access.errors import Forbidden, NotFound


@contextmanager
def _change(conn):
    """One write transaction from the access check to the commit."""
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        yield


def _subjects(conn, user_id):
    """Return (tenant, team ids) for an active user, or None."""
    row = conn.execute("SELECT tenant_id FROM user WHERE id = ? AND active = 1", (user_id,)).fetchone()
    if row is None:
        return None
    teams = conn.execute("""
        WITH RECURSIVE mine(id) AS (
            SELECT t.id FROM team_member m JOIN team t ON t.id = m.team_id WHERE m.user_id = ? AND t.tenant_id = ?
            UNION
            SELECT t.id FROM mine JOIN team_member m ON m.child_team_id = mine.id JOIN team t ON t.id = m.team_id
            WHERE t.tenant_id = ?)
        SELECT id FROM mine""", (user_id, row[0], row[0])).fetchall()
    return row[0], {t for t, in teams}


def _level(conn, user_id, kind, place_id):
    who = _subjects(conn, user_id)
    if who is None:
        return 0
    tenant, teams = who
    found, inherit, trashed, seen = None, True, False, set()
    if kind == "document":
        row = conn.execute("SELECT folder_id, owner_id, trashed FROM document WHERE id = ? AND tenant_id = ?", (place_id, tenant)).fetchone()
        if row is None:
            return 0
        parent, owner, trashed = row[0], row[1], bool(row[2])
        found = 3 if owner == user_id else _rules(conn, "document_id", place_id, user_id, teams)
    else:
        parent = place_id
        if conn.execute("SELECT 1 FROM folder WHERE id = ? AND tenant_id = ?", (place_id, tenant)).fetchone() is None:
            return 0
    while parent is not None and parent not in seen:
        seen.add(parent)
        row = conn.execute("SELECT parent_id, private, trashed FROM folder WHERE id = ? AND tenant_id = ?", (parent, tenant)).fetchone()
        if row is None:
            break
        if found is None and inherit:
            found = _rules(conn, "folder_id", parent, user_id, teams)
        parent, inherit, trashed = row[0], inherit and not row[1], trashed or bool(row[2])
    found = found or 0
    return 0 if trashed and found < 3 else found


def _rules(conn, column, place_id, user_id, teams):
    levels = [level for level, user, team in conn.execute("SELECT level, user_id, team_id FROM rule WHERE {} = ?".format(column), (place_id,))
              if user == user_id or team in teams]
    return None if not levels else 0 if 0 in levels else max(levels)


def _need(conn, user_id, kind, place_id, wanted):
    got = _level(conn, user_id, kind, place_id)
    if got < 1:
        raise NotFound()
    if got < wanted:
        raise Forbidden()


def level(conn, user_id, document_id):
    return _level(conn, user_id, "document", document_id)


def read(conn, user_id, document_id):
    _need(conn, user_id, "document", document_id, 1)
    return conn.execute("SELECT body FROM document WHERE id = ?", (document_id,)).fetchone()[0]


def search(conn, user_id, text, limit=20, after=0):
    found = []
    for document_id, title in conn.execute("SELECT id, title FROM document WHERE id > ? AND instr(lower(title), lower(?)) ORDER BY id",
                                           (after, text)).fetchall():
        if len(found) >= limit:
            break
        if _level(conn, user_id, "document", document_id):
            found.append({"id": document_id, "title": title})
    return found


def set_rule(conn, user_id, place, subject, level):
    if level is not None and (type(level) is not int or not 0 <= level <= 3):
        raise ValueError("level must be 0 to 3 or None")
    place_column = {"folder": "folder_id", "document": "document_id"}[place[0]]
    table, subject_column = {"user": ("user", "user_id"), "team": ("team", "team_id")}[subject[0]]
    with _change(conn):
        _need(conn, user_id, place[0], place[1], 3)
        if conn.execute("SELECT 1 FROM {} WHERE id = ? AND tenant_id = (SELECT tenant_id FROM user WHERE id = ?)".format(table),
                        (subject[1], user_id)).fetchone() is None:
            raise NotFound()
        conn.execute("DELETE FROM rule WHERE {} = ? AND {} = ?".format(place_column, subject_column), (place[1], subject[1]))
        if level is not None:
            conn.execute("INSERT INTO rule ({}, {}, level) VALUES (?, ?, ?)".format(place_column, subject_column), (place[1], subject[1], level))


def move(conn, user_id, document_id, folder_id):
    with _change(conn):
        _need(conn, user_id, "document", document_id, 3)
        _need(conn, user_id, "folder", folder_id, 2)
        conn.execute("UPDATE document SET folder_id = ? WHERE id = ?", (folder_id, document_id))


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_link(conn, user_id, document_id, now, ttl, uses):
    token = secrets.token_urlsafe(32)
    with _change(conn):
        _need(conn, user_id, "document", document_id, 2)
        conn.execute("INSERT INTO link (token_hash, document_id, created_by, expires_at, uses_left) VALUES (?, ?, ?, ?, ?)",
                     (_hash(token), document_id, user_id, now + ttl, uses))
    return token


def open_link(conn, token, now):
    with _change(conn):
        row = conn.execute("SELECT id, document_id, created_by FROM link WHERE token_hash = ? AND expires_at > ? AND uses_left > 0",
                           (_hash(token), now)).fetchone()
        if row is None or _level(conn, row[2], "document", row[1]) < 2:
            raise NotFound()
        conn.execute("UPDATE link SET uses_left = uses_left - 1 WHERE id = ?", (row[0],))
        return conn.execute("SELECT body FROM document WHERE id = ?", (row[1],)).fetchone()[0]
