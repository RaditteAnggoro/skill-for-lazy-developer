CREATE TABLE organizations (
    id          serial PRIMARY KEY,
    name        varchar(120) NOT NULL UNIQUE
);

CREATE TABLE users (
    id              serial PRIMARY KEY,
    organization_id integer NOT NULL REFERENCES organizations (id),
    email           varchar(255) NOT NULL UNIQUE,
    full_name       varchar(120) NOT NULL,
    is_agent        boolean NOT NULL DEFAULT false
);

CREATE TABLE sla_policies (
    organization_id  integer NOT NULL,
    priority         varchar(10) NOT NULL,
    response_minutes integer NOT NULL,
    PRIMARY KEY (organization_id, priority),
    CONSTRAINT fk_sla_org FOREIGN KEY (organization_id) REFERENCES organizations (id)
);

CREATE TABLE tickets (
    id              serial PRIMARY KEY,
    organization_id integer NOT NULL,
    requester_id    integer NOT NULL,
    assignee_id     integer,
    subject         varchar(200) NOT NULL,
    priority        varchar(10) NOT NULL DEFAULT 'normal',
    status          varchar(20) NOT NULL DEFAULT 'open',
    created_at      timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE tickets
    ADD CONSTRAINT fk_tickets_requester FOREIGN KEY (requester_id) REFERENCES users (id);
ALTER TABLE tickets
    ADD CONSTRAINT fk_tickets_sla FOREIGN KEY (organization_id, priority)
    REFERENCES sla_policies (organization_id, priority);

CREATE INDEX ix_tickets_status ON tickets (status);

CREATE TABLE comments (
    id          serial PRIMARY KEY,
    ticket_id   integer NOT NULL REFERENCES tickets (id) ON DELETE CASCADE,
    author_id   integer NOT NULL,
    body        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tags (
    id    serial PRIMARY KEY,
    label varchar(50) NOT NULL UNIQUE
);

CREATE TABLE ticket_tags (
    ticket_id integer NOT NULL REFERENCES tickets (id) ON DELETE CASCADE,
    tag_id    integer NOT NULL REFERENCES tags (id),
    PRIMARY KEY (ticket_id, tag_id)
);
