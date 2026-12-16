-- Memory tags: the same concept-tag vocabulary the source/document rows
-- carry, so a memory can be filed and recalled beside the material it came
-- from.  Empty array for every pre-existing row.
ALTER TABLE memories ADD COLUMN tags_json TEXT NOT NULL DEFAULT '[]';
