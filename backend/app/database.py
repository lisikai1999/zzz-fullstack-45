import aiosqlite
from .config import settings

_db: aiosqlite.Connection | None = None


async def get_db() -> aiosqlite.Connection:
    global _db
    if _db is None:
        _db = await aiosqlite.connect(settings.database_url)
        _db.row_factory = aiosqlite.Row
        await _init_schema(_db)
    return _db


async def close_db():
    global _db
    if _db:
        await _db.close()
        _db = None


async def _init_schema(db: aiosqlite.Connection):
    await db.executescript("""
        CREATE TABLE IF NOT EXISTS rooms (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            closed_at TIMESTAMP,
            max_participants INTEGER DEFAULT 10,
            is_active BOOLEAN DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS participants (
            id TEXT PRIMARY KEY,
            room_id TEXT NOT NULL REFERENCES rooms(id),
            display_name TEXT NOT NULL,
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            left_at TIMESTAMP,
            is_active BOOLEAN DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS quality_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id TEXT NOT NULL REFERENCES rooms(id),
            participant_id TEXT NOT NULL REFERENCES participants(id),
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            direction TEXT NOT NULL,
            track_kind TEXT NOT NULL,
            bitrate_bps INTEGER,
            packet_loss_pct REAL,
            jitter_ms REAL,
            rtt_ms REAL,
            resolution_width INTEGER,
            resolution_height INTEGER,
            fps INTEGER,
            active_layer INTEGER
        );
    """)
    await db.commit()
