-- 002: every spreadsheet column becomes a merge field (C5).
-- Extra column values per contact, as a JSON object {"field": "value"}.
ALTER TABLE import_contacts ADD COLUMN fields TEXT NOT NULL DEFAULT '{}';
