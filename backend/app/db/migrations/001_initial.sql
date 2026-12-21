-- 001: initial schema.
-- The CHECK lists include every status the roadmap plans (cancel/recovery in
-- C4, unconfirmed sends in C9): changing a CHECK in SQLite needs a table
-- rebuild, so the values are fixed here even before code uses them.

CREATE TABLE imports (
    id          TEXT PRIMARY KEY,
    filename    TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE import_contacts (
    import_id   TEXT    NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    name        TEXT    NOT NULL,
    phone       TEXT    NOT NULL,
    valid       INTEGER NOT NULL CHECK (valid IN (0, 1)),
    error       TEXT,
    PRIMARY KEY (import_id, position)
);

CREATE TABLE campaigns (
    id               TEXT PRIMARY KEY,
    import_id        TEXT REFERENCES imports(id) ON DELETE SET NULL,
    name             TEXT NOT NULL,
    template         TEXT NOT NULL,
    status           TEXT NOT NULL CHECK (status IN (
                         'pending', 'running', 'completed', 'failed',
                         'cancelled', 'interrupted')),
    current_contact  TEXT,
    last_error       TEXT,
    created_at       TEXT NOT NULL
);

CREATE INDEX campaigns_status ON campaigns(status);

CREATE TABLE recipients (
    id           INTEGER PRIMARY KEY,
    campaign_id  TEXT    NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    position     INTEGER NOT NULL,
    name         TEXT    NOT NULL,
    phone        TEXT    NOT NULL,
    message      TEXT    NOT NULL,
    status       TEXT    NOT NULL DEFAULT 'pending' CHECK (status IN (
                     'pending', 'sending', 'sent', 'sent_unconfirmed',
                     'failed', 'unknown')),
    error        TEXT,
    UNIQUE (campaign_id, phone)
);

CREATE INDEX recipients_campaign_status ON recipients(campaign_id, status);
