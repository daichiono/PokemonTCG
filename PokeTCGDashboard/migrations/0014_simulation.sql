-- Simulation is separate from matches, recipes, inventory and existing backup contracts.
CREATE TABLE simulation_reports (
  id TEXT PRIMARY KEY, manifest_hash TEXT NOT NULL, observations_hash TEXT NOT NULL,
  analysis_hash TEXT NOT NULL, semantic_hash TEXT NOT NULL UNIQUE, before_id TEXT NOT NULL, after_id TEXT NOT NULL,
  recorded INTEGER NOT NULL, planned INTEGER NOT NULL, completed INTEGER NOT NULL,
  imported_at TEXT NOT NULL, imported_by TEXT NOT NULL
);
CREATE INDEX simulation_report_order ON simulation_reports(imported_at DESC,id);
CREATE TABLE simulation_parts (
  report_id TEXT NOT NULL REFERENCES simulation_reports(id), part INTEGER NOT NULL,
  payload_text TEXT NOT NULL, PRIMARY KEY(report_id,part)
);
CREATE TABLE simulation_conditions (
  manifest_hash TEXT NOT NULL, condition_id INTEGER NOT NULL, signature TEXT NOT NULL,
  PRIMARY KEY(manifest_hash,condition_id)
);
CREATE TABLE simulation_plans (manifest_hash TEXT PRIMARY KEY, identity_signature TEXT NOT NULL);
CREATE TRIGGER simulation_plan_conflict BEFORE INSERT ON simulation_plans
WHEN EXISTS(SELECT 1 FROM simulation_plans WHERE manifest_hash=NEW.manifest_hash AND identity_signature<>NEW.identity_signature)
BEGIN SELECT RAISE(ABORT,'simulation_plan_conflict'); END;
CREATE TRIGGER simulation_conflict BEFORE INSERT ON simulation_conditions
WHEN EXISTS(SELECT 1 FROM simulation_conditions WHERE manifest_hash=NEW.manifest_hash
 AND condition_id=NEW.condition_id AND signature<>NEW.signature)
BEGIN SELECT RAISE(ABORT,'simulation_condition_conflict'); END;
