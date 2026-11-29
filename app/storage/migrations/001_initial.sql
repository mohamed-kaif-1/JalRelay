CREATE TABLE workspaces (
    workspace_id TEXT PRIMARY KEY NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE actors (
    workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id),
    actor_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('volunteer', 'coordinator')),
    display_name TEXT NOT NULL,
    PRIMARY KEY (workspace_id, actor_id)
);

CREATE UNIQUE INDEX one_coordinator_per_workspace
    ON actors (workspace_id) WHERE role = 'coordinator';

CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY NOT NULL,
    workspace_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    csrf_hash TEXT NOT NULL,
    actor_epoch INTEGER NOT NULL DEFAULT 0 CHECK (actor_epoch >= 0),
    created_at TEXT NOT NULL,
    FOREIGN KEY (workspace_id, actor_id) REFERENCES actors(workspace_id, actor_id)
);

CREATE TABLE sources (
    source_id TEXT PRIMARY KEY NOT NULL,
    display_name_ta TEXT NOT NULL,
    display_name_en TEXT NOT NULL,
    display_name_tanglish TEXT NOT NULL,
    aliases_json TEXT NOT NULL
);

CREATE TABLE reports (
    workspace_id TEXT NOT NULL,
    report_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    coordinator_id TEXT,
    version INTEGER NOT NULL CHECK (version >= 1),
    state TEXT NOT NULL CHECK (state IN ('draft', 'submitted', 'needs_information', 'accepted')),
    source_id TEXT REFERENCES sources(source_id),
    sample_id TEXT,
    test_type TEXT NOT NULL DEFAULT 'h2s_observation' CHECK (test_type = 'h2s_observation'),
    collected_at TEXT,
    observed_at TEXT,
    appearance TEXT CHECK (appearance IN ('blackened', 'unchanged', 'unclear')),
    submission_round INTEGER NOT NULL DEFAULT 0 CHECK (submission_round >= 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, report_id),
    FOREIGN KEY (workspace_id, owner_id) REFERENCES actors(workspace_id, actor_id),
    FOREIGN KEY (workspace_id, coordinator_id) REFERENCES actors(workspace_id, actor_id)
);

CREATE INDEX reports_by_workspace_updated ON reports (workspace_id, updated_at DESC);
CREATE INDEX reports_by_workspace_sample ON reports (workspace_id, sample_id);

CREATE TABLE events (
    workspace_id TEXT NOT NULL,
    event_id TEXT NOT NULL,
    report_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    actor_name TEXT NOT NULL,
    action TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    previous_state TEXT CHECK (previous_state IN ('draft', 'submitted', 'needs_information', 'accepted')),
    new_state TEXT NOT NULL CHECK (new_state IN ('draft', 'submitted', 'needs_information', 'accepted')),
    reason TEXT,
    submission_round INTEGER NOT NULL CHECK (submission_round >= 0),
    report_version INTEGER NOT NULL CHECK (report_version >= 1),
    PRIMARY KEY (workspace_id, event_id),
    UNIQUE (workspace_id, report_id, report_version),
    FOREIGN KEY (workspace_id, report_id) REFERENCES reports(workspace_id, report_id),
    FOREIGN KEY (workspace_id, actor_id) REFERENCES actors(workspace_id, actor_id)
);

CREATE TABLE submissions (
    workspace_id TEXT NOT NULL,
    report_id TEXT NOT NULL,
    report_version INTEGER NOT NULL CHECK (report_version >= 1),
    submission_round INTEGER NOT NULL CHECK (submission_round >= 1),
    submitted_at TEXT NOT NULL,
    PRIMARY KEY (workspace_id, report_id, submission_round),
    UNIQUE (workspace_id, report_id, report_version),
    FOREIGN KEY (workspace_id, report_id) REFERENCES reports(workspace_id, report_id)
);

CREATE TABLE confirmations (
    workspace_id TEXT NOT NULL,
    token_hash TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    report_id TEXT NOT NULL,
    report_version INTEGER NOT NULL CHECK (report_version >= 1),
    expires_at TEXT NOT NULL,
    consumed_round INTEGER,
    PRIMARY KEY (workspace_id, token_hash),
    FOREIGN KEY (workspace_id, actor_id) REFERENCES actors(workspace_id, actor_id),
    FOREIGN KEY (workspace_id, report_id) REFERENCES reports(workspace_id, report_id),
    FOREIGN KEY (workspace_id, report_id, consumed_round)
        REFERENCES submissions(workspace_id, report_id, submission_round)
);

CREATE TABLE request_operations (
    workspace_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    response_json TEXT NOT NULL,
    PRIMARY KEY (workspace_id, actor_id, request_id),
    FOREIGN KEY (workspace_id, actor_id) REFERENCES actors(workspace_id, actor_id)
);

CREATE TABLE usage_counters (
    kind TEXT NOT NULL CHECK (kind IN ('provider_day', 'session')),
    counter_key TEXT NOT NULL,
    call_count INTEGER NOT NULL CHECK (call_count >= 0),
    PRIMARY KEY (kind, counter_key)
);
