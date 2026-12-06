ALTER TABLE kb.chunks ADD COLUMN citation_url text;
UPDATE kb.chunks ch SET citation_url = s.url FROM kb.sources s WHERE ch.provider_id = s.provider_id;
ALTER TABLE kb.chunks ALTER COLUMN citation_url SET NOT NULL;
