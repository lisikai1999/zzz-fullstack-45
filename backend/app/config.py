from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "WebRTC SFU"
    database_url: str = "conference.db"
    max_participants_per_room: int = 10
    ice_servers: list[dict] = [{"urls": ["stun:stun.l.google.com:19302"]}]

    gcc_initial_bitrate_bps: int = 500_000
    gcc_min_bitrate_bps: int = 100_000
    gcc_max_bitrate_bps: int = 5_000_000

    fec_default_group_size: int = 5
    nack_buffer_size: int = 300
    jitter_buffer_target_ms: float = 50.0

    class Config:
        env_prefix = "SFU_"


settings = Settings()
