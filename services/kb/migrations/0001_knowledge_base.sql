CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE SCHEMA IF NOT EXISTS kb;

CREATE TABLE kb.cards (
    id text PRIMARY KEY,
    card jsonb NOT NULL,
    tags text[] NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (card->>'id' = id)
);
CREATE INDEX kb_card_tags ON kb.cards USING gin(tags);

CREATE TABLE kb.card_aliases (
    alias text PRIMARY KEY,
    card_id text NOT NULL REFERENCES kb.cards(id)
);
CREATE INDEX kb_card_aliases_card ON kb.card_aliases(card_id);

CREATE TABLE kb.identities (
    identity text PRIMARY KEY,
    card_id text NOT NULL REFERENCES kb.cards(id)
);
CREATE INDEX kb_identities_card ON kb.identities(card_id);

CREATE TABLE kb.sources (
    provider_id text PRIMARY KEY,
    card_id text NOT NULL REFERENCES kb.cards(id),
    source text NOT NULL,
    source_id text NOT NULL,
    url text NOT NULL,
    published_at timestamptz,
    fetched_at timestamptz NOT NULL,
    record jsonb NOT NULL,
    UNIQUE (source, source_id),
    CHECK (source IN ('hackernews', 'github', 'stackexchange'))
);
CREATE INDEX kb_source_card ON kb.sources(card_id);
CREATE INDEX kb_source_date ON kb.sources(source, published_at DESC);
CREATE INDEX kb_published ON kb.sources(published_at DESC);

CREATE TABLE kb.citations (
    evidence_id text PRIMARY KEY,
    provider_id text NOT NULL,
    evidence jsonb NOT NULL,
    exclusion text
);

CREATE TABLE kb.embedding_cache (
    model_key text NOT NULL,
    text_hash text NOT NULL,
    embedding vector(384) NOT NULL,
    PRIMARY KEY (model_key, text_hash)
);

CREATE TABLE kb.chunks (
    evidence_id text PRIMARY KEY,
    provider_id text NOT NULL REFERENCES kb.sources(provider_id),
    model_key text NOT NULL,
    text_hash text NOT NULL,
    text text NOT NULL,
    embedding vector(384) NOT NULL,
    active boolean NOT NULL DEFAULT true,
    retrieved_at timestamptz NOT NULL,
    document tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    FOREIGN KEY (model_key, text_hash) REFERENCES kb.embedding_cache(model_key, text_hash),
    CHECK (length(text) > 0 AND vector_norm(embedding) > 0)
);
CREATE INDEX kb_chunk_provider ON kb.chunks(provider_id) WHERE active;
CREATE INDEX kb_chunk_fts ON kb.chunks USING gin(document) WHERE active;
CREATE INDEX kb_chunk_vector ON kb.chunks USING hnsw(embedding vector_cosine_ops) WHERE active;

CREATE TABLE kb.ingestion_runs (
    id uuid PRIMARY KEY,
    snapshot_sha256 text NOT NULL,
    model_key text NOT NULL,
    status text NOT NULL CHECK (status IN ('running', 'interrupted', 'failed', 'passed')),
    resumed_from uuid REFERENCES kb.ingestion_runs(id),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    completed_at timestamptz,
    completed_groups integer NOT NULL DEFAULT 0 CHECK (completed_groups >= 0),
    batches integer NOT NULL DEFAULT 0 CHECK (batches >= 0),
    total_groups integer NOT NULL CHECK (total_groups >= completed_groups),
    new_cards integer NOT NULL DEFAULT 0,
    updated_cards integer NOT NULL DEFAULT 0,
    new_embeddings integer NOT NULL DEFAULT 0,
    error text
);
CREATE INDEX kb_runs_latest ON kb.ingestion_runs(started_at DESC);
