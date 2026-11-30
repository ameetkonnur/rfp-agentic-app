PRAGMA foreign_keys = ON;

CREATE TABLE organizations (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  country_code TEXT,
  organization_type TEXT NOT NULL
);

CREATE TABLE tenders (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  framework TEXT NOT NULL,
  region TEXT NOT NULL,
  source_type TEXT NOT NULL CHECK (source_type IN ('Autonomous', 'Manual')),
  source_name TEXT NOT NULL,
  current_stage TEXT NOT NULL,
  fit_score INTEGER,
  value_sek INTEGER NOT NULL,
  published_date TEXT,
  bid_delivery_date TEXT NOT NULL,
  delivery_start_date TEXT,
  delivery_start_confidence TEXT,
  project_duration_months INTEGER,
  duration_confidence TEXT,
  component_key TEXT NOT NULL,
  primary_supplier_id TEXT REFERENCES organizations(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE tender_updates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tender_id TEXT NOT NULL REFERENCES tenders(id),
  actor_name TEXT NOT NULL,
  actor_type TEXT NOT NULL CHECK (actor_type IN ('Person', 'Agent')),
  functional_area TEXT NOT NULL,
  stage TEXT NOT NULL,
  message TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE agent_runs (
  id TEXT PRIMARY KEY,
  tender_id TEXT NOT NULL REFERENCES tenders(id),
  agent_name TEXT NOT NULL,
  input_version TEXT NOT NULL,
  status TEXT NOT NULL,
  started_at TEXT NOT NULL,
  completed_at TEXT,
  output_json TEXT,
  human_gate_required INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE regulations (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  jurisdiction TEXT NOT NULL,
  functional_area TEXT NOT NULL
);

CREATE TABLE tender_regulations (
  tender_id TEXT NOT NULL REFERENCES tenders(id),
  regulation_id TEXT NOT NULL REFERENCES regulations(id),
  applicability_reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'Applicable',
  PRIMARY KEY (tender_id, regulation_id)
);

CREATE TABLE historical_projects (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK (outcome IN ('Won', 'Lost')),
  framework TEXT NOT NULL,
  region TEXT NOT NULL,
  component_key TEXT NOT NULL,
  delay_weeks INTEGER NOT NULL DEFAULT 0,
  penalty_sek INTEGER NOT NULL DEFAULT 0,
  cause TEXT NOT NULL,
  lesson TEXT NOT NULL
);

CREATE TABLE tender_precedents (
  tender_id TEXT NOT NULL REFERENCES tenders(id),
  historical_project_id TEXT NOT NULL REFERENCES historical_projects(id),
  relevance_score INTEGER NOT NULL,
  PRIMARY KEY (tender_id, historical_project_id)
);

CREATE TABLE tender_risks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tender_id TEXT NOT NULL REFERENCES tenders(id),
  severity TEXT NOT NULL,
  functional_area TEXT NOT NULL,
  title TEXT NOT NULL,
  evidence TEXT NOT NULL,
  mitigation TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'Open'
);

CREATE TABLE licence_requirements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tender_id TEXT NOT NULL REFERENCES tenders(id),
  classification TEXT NOT NULL,
  licence_route TEXT NOT NULL,
  lead_days INTEGER NOT NULL,
  submit_by_date TEXT,
  evidence_json TEXT NOT NULL,
  approval_status TEXT NOT NULL DEFAULT 'Draft'
);

CREATE TABLE competitors (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  public_positioning TEXT NOT NULL
);

CREATE TABLE tender_competitors (
  tender_id TEXT NOT NULL REFERENCES tenders(id),
  competitor_id TEXT NOT NULL REFERENCES competitors(id),
  likelihood_score INTEGER NOT NULL,
  rationale TEXT NOT NULL,
  confirmed_bidder INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (tender_id, competitor_id)
);

CREATE INDEX idx_tenders_stage ON tenders(current_stage);
CREATE INDEX idx_tender_updates_tender ON tender_updates(tender_id, created_at);
CREATE INDEX idx_agent_runs_tender ON agent_runs(tender_id, started_at);
CREATE INDEX idx_tender_risks_tender ON tender_risks(tender_id, status);
