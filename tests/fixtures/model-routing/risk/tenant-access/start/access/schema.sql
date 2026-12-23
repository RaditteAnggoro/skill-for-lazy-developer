CREATE TABLE user (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE team (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL
);
CREATE TABLE team_member (                -- one of user_id and child_team_id is set
    team_id INTEGER NOT NULL,
    user_id INTEGER,
    child_team_id INTEGER
);
CREATE TABLE folder (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    parent_id INTEGER,
    private INTEGER NOT NULL DEFAULT 0,
    trashed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE document (
    id INTEGER PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    folder_id INTEGER,
    owner_id INTEGER,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    trashed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE rule (                       -- one of folder_id and document_id, and one of user_id and team_id is set
    id INTEGER PRIMARY KEY,
    folder_id INTEGER,
    document_id INTEGER,
    user_id INTEGER,
    team_id INTEGER,
    level INTEGER NOT NULL
);
CREATE TABLE link (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,      -- hex
    document_id INTEGER NOT NULL,
    created_by INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    uses_left INTEGER NOT NULL
);
