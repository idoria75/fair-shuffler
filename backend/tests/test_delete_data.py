"""DELETE /api/data: erases every table, the login and the recordings."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import httpx
from conftest import T0, player
from fastapi.testclient import TestClient

from fair_shuffler.config import Settings
from fair_shuffler.db import wipe
from fair_shuffler.main import create_app
from fair_shuffler.spotify.models import parse_player
from fair_shuffler.spotify.tokens import Tokens


def make_app(tmp_path):
    settings = Settings("cid", "secret", "https://x.test", tmp_path, record_dir=tmp_path / "rec")
    transport = httpx.MockTransport(lambda request: httpx.Response(204))
    return settings, create_app(settings, transport=transport, start_monitor=False)


def fill(conn):
    at = "2026-11-30T12:00:00.000Z"
    for sql in (
        f"INSERT INTO tracks VALUES ('t', 'T', '[]', '', NULL, 1, '{at}')",
        f"INSERT INTO plays (track_uri, started_at, outcome) VALUES ('t', '{at}', 'play')",
        "INSERT INTO settings VALUES ('spotify_user_id', 'u')",
        f"INSERT INTO contexts (uri, type, name, synced_at) VALUES ('c', 'playlist', 'C', '{at}')",
        "INSERT INTO context_tracks VALUES ('c', 0, 't')",
        f"INSERT INTO shows VALUES ('s', 'S', '', '{at}')",
        f"INSERT INTO episodes VALUES ('e', 's', 'E', 1, '{at}')",
        "INSERT INTO episode_listens (episode_uri, started_at, ended_at, listened_ms)"
        f" VALUES ('e', '{at}', '{at}', 1)",
        f"INSERT INTO shuffle_sessions (context_uri, seed, started_at) VALUES ('c', 1, '{at}')",
        f"INSERT INTO shuffle_picks (session_id, track_uri, queued_at) VALUES (1, 't', '{at}')",
    ):
        conn.execute(sql)


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_wipe_covers_every_table(tmp_path):
    _, app = make_app(tmp_path)
    with TestClient(app):
        conn = app.state.ctx.conn
        names = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            if not r[0].startswith("sqlite_")
        }
    assert names - {"schema_migrations"} == set(wipe.TABLES)


def test_delete_erases_everything_and_disconnects(tmp_path):
    settings, app = make_app(tmp_path)
    settings.record_dir.mkdir()
    (settings.record_dir / "player-20261130.jsonl").write_text("{}")
    with TestClient(app) as c:
        ctx = app.state.ctx
        ctx.store.save(Tokens("a", "r", T0 + timedelta(hours=1), T0))
        fill(ctx.conn)
        # A song is being tracked in memory when the data is deleted.
        ctx.monitor.tracker.observe(parse_player(player("spotify:track:A", 150_000)), T0, 0.0)

        assert c.delete("/api/data").json() == {"deleted": True}

        assert all(count(ctx.conn, t) == 0 for t in wipe.TABLES)
        assert c.get("/api/status").json()["auth"] == {"state": "needs_login"}
        asyncio.run(ctx.monitor.tick())
        ctx.monitor.shutdown()
        assert all(count(ctx.conn, t) == 0 for t in wipe.TABLES)
    assert not settings.token_path.exists()
    assert list(settings.record_dir.iterdir()) == []


async def test_delete_waits_for_a_poll_in_progress(tmp_path):
    _, app = make_app(tmp_path)
    async with app.router.lifespan_context(app):
        ctx = app.state.ctx
        fill(ctx.conn)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            async with ctx.monitor.lock:
                request = asyncio.create_task(c.delete("/api/data"))
                await asyncio.sleep(0.05)
                assert not request.done()
                assert count(ctx.conn, "plays") == 1
            assert (await request).status_code == 200
        assert count(ctx.conn, "plays") == 0
