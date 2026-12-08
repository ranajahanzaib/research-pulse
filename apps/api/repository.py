"""PostgreSQL storage for immutable atlas release documents."""
import json
import os


SCHEMA = """CREATE TABLE IF NOT EXISTS atlas_releases (
    release_id text PRIMARY KEY,
    published_at timestamptz NOT NULL DEFAULT now(),
    document jsonb NOT NULL,
    CHECK (release_id <> '')
);
CREATE INDEX IF NOT EXISTS atlas_releases_published_idx ON atlas_releases (published_at DESC);
"""


def _connect():
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("PostgreSQL serving requires requirements-api.txt") from exc
    return psycopg.connect(os.environ["ATLAS_DATABASE_URL"], connect_timeout=3, options="-c statement_timeout=3000")


def migrate():
    with _connect() as conn:
        conn.execute(SCHEMA)


def put_release(document):
    release_id = document.get("release_id")
    if not isinstance(release_id, str) or not release_id.strip():
        raise ValueError("release document requires a non-empty release_id")
    with _connect() as conn:
        conn.execute("INSERT INTO atlas_releases (release_id, document) VALUES (%s, %s) ON CONFLICT (release_id) DO NOTHING", (release_id, json.dumps(document)))
        row = conn.execute("SELECT document FROM atlas_releases WHERE release_id = %s", (release_id,)).fetchone()
        if row is None or row[0] != document:
            raise ValueError(f"release_id {release_id!r} already exists with different content")


def get_release(release_id=None):
    with _connect() as conn:
        row = conn.execute("SELECT document FROM atlas_releases WHERE (%s::text IS NULL OR release_id = %s) ORDER BY published_at DESC, release_id DESC LIMIT 1", (release_id, release_id)).fetchone()
        return row[0] if row else None


def list_releases():
    with _connect() as conn:
        return [row[0] for row in conn.execute("SELECT jsonb_build_object('release_id', document->'release_id', 'source', document->'source', 'corpus', document->'corpus', 'synthetic', document->'synthetic', 'coverage', document->'coverage', 'published_at', published_at) FROM atlas_releases ORDER BY published_at DESC, release_id DESC LIMIT 100")]
