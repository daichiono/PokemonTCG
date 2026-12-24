-- Dedicated NEW quota DB only. Never apply to the existing Dashboard D1.
CREATE TABLE play_quota_config (
 id INTEGER PRIMARY KEY CHECK(id=1), schema_version INTEGER NOT NULL CHECK(schema_version=1),
 enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
);
INSERT INTO play_quota_config VALUES(1,1,0);
CREATE TABLE play_quota_months (
 month TEXT PRIMARY KEY CHECK(length(month)=7),
 requests INTEGER NOT NULL DEFAULT 0 CHECK(requests BETWEEN 0 AND 6000),
 execution_ms INTEGER NOT NULL DEFAULT 0 CHECK(execution_ms BETWEEN 0 AND 30000000)
);
CREATE TABLE play_quota_attempts (
 id TEXT PRIMARY KEY CHECK(length(id)=32), month TEXT NOT NULL,
 settled INTEGER NOT NULL DEFAULT 0 CHECK(settled IN (0,1)),
 charged_ms INTEGER CHECK(charged_ms BETWEEN 0 AND 60000)
);
CREATE TRIGGER play_quota_reserve BEFORE INSERT ON play_quota_attempts BEGIN
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM play_quota_config WHERE id=1 AND schema_version=1 AND enabled=1)
  THEN RAISE(ABORT,'play_quota_disabled') END;
 SELECT CASE WHEN NEW.month < COALESCE((SELECT MAX(month) FROM play_quota_months),'')
  THEN RAISE(ABORT,'play_quota_clock_rollback') END;
 SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM play_quota_months WHERE month=NEW.month)
  AND (SELECT COUNT(*) FROM play_quota_months)>=120 THEN RAISE(ABORT,'play_quota_history_limit') END;
 INSERT OR IGNORE INTO play_quota_months(month) VALUES(NEW.month);
 UPDATE play_quota_months SET requests=requests+1,execution_ms=execution_ms+60000
  WHERE month=NEW.month AND requests<6000 AND execution_ms+60000<=30000000;
 SELECT CASE WHEN changes()!=1 THEN RAISE(ABORT,'play_quota_exceeded') END;
END;
CREATE TRIGGER play_quota_settle AFTER UPDATE OF settled ON play_quota_attempts
 WHEN OLD.settled=0 AND NEW.settled=1 BEGIN
 SELECT CASE WHEN NEW.charged_ms IS NULL OR NEW.month!=OLD.month THEN RAISE(ABORT,'play_quota_bad_settlement') END;
 UPDATE play_quota_months SET execution_ms=execution_ms-(60000-NEW.charged_ms) WHERE month=OLD.month;
END;
