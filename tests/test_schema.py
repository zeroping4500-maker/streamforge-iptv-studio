"""Migrations must preserve existing rows and only add what is missing."""


def test_init_schema_adds_columns_and_keeps_rows(prepared_db, clean_db):
    import db
    import services

    playlist = services.create_playlist("Legacy playlist")
    channel = services.create_channel(playlist["id"], {
        "name": "Legacy channel",
        "url": "https://example.test/legacy.m3u8",
    })
    with db.get_db() as conn:
        conn.execute(
            "INSERT INTO provider_sources (id, name, url, badge, provider_type, enabled) "
            "VALUES ('src_legacy', 'Legacy source', 'https://example.test/list.m3u', 'M3U', 'm3u', 1)"
        )
        conn.execute("ALTER TABLE channels DROP COLUMN IF EXISTS source_id")
        conn.execute("ALTER TABLE playlists DROP COLUMN IF EXISTS share_version")
        conn.execute("ALTER TABLE provider_sources DROP COLUMN IF EXISTS last_error")

    db.init_schema()

    with db.get_db() as conn:
        channel_row = conn.execute("SELECT * FROM channels WHERE id = %s", (channel["id"],)).fetchone()
        playlist_row = conn.execute("SELECT * FROM playlists WHERE id = %s", (playlist["id"],)).fetchone()
        source_row = conn.execute("SELECT * FROM provider_sources WHERE id = 'src_legacy'").fetchone()
        columns = conn.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE (table_name = 'channels' AND column_name = 'source_id') "
            "OR (table_name = 'playlists' AND column_name = 'share_version') "
            "OR (table_name = 'provider_sources' AND column_name = 'last_error')"
        ).fetchall()
    assert channel_row["name"] == "Legacy channel"
    assert channel_row["url"] == "https://example.test/legacy.m3u8"
    assert channel_row["source_id"] == ""
    assert playlist_row["name"] == "Legacy playlist"
    assert playlist_row["share_version"] == 0
    assert source_row["name"] == "Legacy source"
    assert source_row["last_error"] == ""
    assert {(row["table_name"], row["column_name"]) for row in columns} == {
        ("channels", "source_id"), ("playlists", "share_version"),
        ("provider_sources", "last_error"),
    }
