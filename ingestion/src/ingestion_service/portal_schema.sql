CREATE TABLE IF NOT EXISTS rfp_candidate (
    id TEXT PRIMARY KEY,
    external_reference TEXT NOT NULL UNIQUE,
    agent_run_id TEXT,
    agent_version TEXT,
    source_version_ids TEXT NOT NULL,
    candidate_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_run (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    agent_version TEXT NOT NULL,
    agent_spec_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('complete', 'failed')),
    source_url TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    output_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS rfp (
    id TEXT PRIMARY KEY,
    external_reference TEXT,
    origin_candidate_id TEXT UNIQUE,
    title TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'withdrawn')),
    current_stage TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (source_type IN ('manual', 'autonomous')),
    procurement_framework TEXT NOT NULL,
    region_codes TEXT NOT NULL,
    response_due_at TEXT NOT NULL,
    estimated_value TEXT,
    currency_code TEXT,
    security_classification TEXT NOT NULL CHECK (security_classification = 'unclassified'),
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS workflow_instance (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL UNIQUE REFERENCES rfp(id),
    current_stage TEXT NOT NULL,
    stage_entered_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS workflow_transition (
    id TEXT PRIMARY KEY,
    workflow_id TEXT NOT NULL REFERENCES workflow_instance(id),
    previous_stage TEXT,
    next_stage TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    rationale TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS source_document (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL REFERENCES rfp(id),
    title TEXT NOT NULL,
    document_type TEXT NOT NULL,
    security_classification TEXT NOT NULL CHECK (security_classification = 'unclassified'),
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS source_version (
    id TEXT PRIMARY KEY,
    source_document_id TEXT NOT NULL REFERENCES source_document(id),
    source_url TEXT NOT NULL,
    content_hash TEXT,
    agent_run_id TEXT,
    agent_version TEXT,
    source_version_ids TEXT NOT NULL,
    retrieved_at TEXT,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL
);

-- check_name set: deterministic check in code. NULL: an AI model judges the plain-language text.
CREATE TABLE IF NOT EXISTS screening_rule (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    text TEXT NOT NULL,
    check_name TEXT,
    params TEXT NOT NULL,
    stages TEXT NOT NULL,
    weight INTEGER NOT NULL CHECK (weight BETWEEN 0 AND 100),
    hard INTEGER NOT NULL,
    enabled INTEGER NOT NULL,
    position INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS screening_setting (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS portal_setting (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS screening_result (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL REFERENCES rfp(id),
    rfp_version INTEGER NOT NULL,
    stage TEXT NOT NULL,
    rules_digest TEXT NOT NULL,
    agent_version TEXT NOT NULL,
    agent_spec_digest TEXT NOT NULL,
    score INTEGER NOT NULL,
    eligible INTEGER NOT NULL,
    recommendation TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Historic RFPs replayed through the agents. Kept apart from rfp so a backtest never touches live tenders.
CREATE TABLE IF NOT EXISTS backtest_case (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    outcome TEXT,
    document_text TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rfp_stage ON rfp(current_stage, status);
CREATE INDEX IF NOT EXISTS idx_transition_workflow ON workflow_transition(workflow_id, created_at);

CREATE TABLE IF NOT EXISTS bid_input (
    rfp_id TEXT PRIMARY KEY REFERENCES rfp(id),
    inputs_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bid_evidence (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL REFERENCES rfp(id),
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    reference TEXT NOT NULL,
    supplier TEXT NOT NULL,
    valid_until TEXT NOT NULL,
    note TEXT NOT NULL,
    added_at TEXT NOT NULL,
    added_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bid_layer_input (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL REFERENCES rfp(id),
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    prepared_by TEXT NOT NULL,
    added_at TEXT NOT NULL,
    added_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bid_document (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL REFERENCES rfp(id),
    kind TEXT NOT NULL CHECK (kind IN ('buyer', 'proposal')),
    name TEXT NOT NULL,
    text TEXT NOT NULL,
    added_at TEXT NOT NULL,
    added_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bid_document_ai_hold (
    document_id TEXT PRIMARY KEY REFERENCES bid_document(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tender_supply_plan (
    rfp_id TEXT PRIMARY KEY REFERENCES rfp(id),
    version INTEGER NOT NULL,
    plan_json TEXT NOT NULL,
    workflow_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bid_proof_file (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL REFERENCES rfp(id),
    evidence_id TEXT NOT NULL REFERENCES bid_evidence(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL,
    media_type TEXT NOT NULL,
    content_base64 TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    text TEXT NOT NULL,
    added_at TEXT NOT NULL,
    added_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bid_decision (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL REFERENCES rfp(id),
    code TEXT NOT NULL,
    stage TEXT NOT NULL,
    applies INTEGER NOT NULL,
    trigger_text TEXT,
    status TEXT NOT NULL CHECK (status IN ('na', 'pending', 'proposed', 'held', 'approved', 'rejected', 'stale')),
    recommendation_json TEXT,
    agent_id TEXT,
    assessed_at TEXT,
    decided_by TEXT,
    decided_at TEXT,
    decision_note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (rfp_id, code)
);

CREATE TABLE IF NOT EXISTS bid_decision_event (
    id TEXT PRIMARY KEY,
    rfp_id TEXT NOT NULL REFERENCES rfp(id),
    code TEXT NOT NULL,
    event TEXT NOT NULL,
    status TEXT NOT NULL,
    actor TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_run (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    finished_at TEXT,
    model TEXT NOT NULL,
    mode TEXT NOT NULL,
    runs INTEGER NOT NULL,
    status TEXT NOT NULL,
    result_json TEXT,
    error TEXT
);

CREATE TABLE IF NOT EXISTS ai_usage (
    id TEXT PRIMARY KEY,
    rfp_id TEXT,
    candidate_ref TEXT,
    agent TEXT NOT NULL,
    stage TEXT,
    purpose TEXT,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ai_usage_rfp_idx ON ai_usage (rfp_id);

DROP VIEW IF EXISTS portfolio_dashboard_v;
CREATE VIEW portfolio_dashboard_v AS
SELECT r.*, w.id AS workflow_id, w.stage_entered_at
FROM rfp r JOIN workflow_instance w ON w.rfp_id = r.id;
