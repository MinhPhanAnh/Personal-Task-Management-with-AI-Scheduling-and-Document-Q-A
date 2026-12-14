CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL UNIQUE CHECK (email = lower(email)),
    password_hash text,
    google_subject text UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (password_hash IS NOT NULL OR google_subject IS NOT NULL)
);

CREATE TABLE sessions (
    token_hash text PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    csrf_token text NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE INDEX sessions_expiry_idx ON sessions (expires_at);

CREATE TABLE tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 160),
    description text NOT NULL DEFAULT '' CHECK (length(description) <= 4000),
    priority text NOT NULL CHECK (priority IN ('none', 'low', 'high', 'urgent')),
    day date,
    start_at timestamptz,
    end_at timestamptz,
    completed boolean NOT NULL DEFAULT false,
    CHECK (
        (day IS NOT NULL AND start_at IS NULL AND end_at IS NULL)
        OR (day IS NULL AND start_at IS NOT NULL AND end_at IS NOT NULL
            AND end_at >= start_at + interval '15 minutes'
            AND mod(extract(epoch FROM start_at AT TIME ZONE 'Asia/Ho_Chi_Minh'), 900) = 0
            AND mod(extract(epoch FROM end_at AT TIME ZONE 'Asia/Ho_Chi_Minh'), 900) = 0
            AND end_at AT TIME ZONE 'Asia/Ho_Chi_Minh' <= date_trunc('day', start_at AT TIME ZONE 'Asia/Ho_Chi_Minh') + interval '1 day')
    )
);
CREATE INDEX tasks_day_idx ON tasks (user_id, day);
CREATE INDEX tasks_time_idx ON tasks (user_id, start_at);

CREATE TABLE documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    filename text NOT NULL,
    storage_name text NOT NULL UNIQUE,
    mime_type text NOT NULL,
    size_bytes integer NOT NULL CHECK (size_bytes > 0),
    uploaded_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'processing', 'waiting', 'ready', 'error')),
    error text,
    processing_token uuid,
    lease_until timestamptz
);
CREATE INDEX documents_owner_idx ON documents (user_id, uploaded_at DESC);
CREATE INDEX documents_work_idx ON documents (status, uploaded_at);

CREATE TABLE document_chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    ordinal integer NOT NULL CHECK (ordinal > 0),
    location text NOT NULL,
    content text NOT NULL CHECK (length(content) > 0),
    embedding vector(768) NOT NULL,
    UNIQUE (document_id, ordinal)
);
