-- The boot-time auto-resume's crash guard (D5): a run the server keeps
-- failing to resume on boot stops being a candidate after this many
-- attempts, so a poison checkpoint can never turn every boot into a
-- spend loop.
ALTER TABLE run_resume ADD COLUMN resume_attempts INTEGER NOT NULL DEFAULT 0;
