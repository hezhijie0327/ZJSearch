-- The ``gap`` memory kind is retired (open questions live in the
-- findings ledger and the 继续调研 follow-up, never in the persona
-- store): the stored rows leave with the contract change.
DELETE FROM memories WHERE kind = 'gap';
