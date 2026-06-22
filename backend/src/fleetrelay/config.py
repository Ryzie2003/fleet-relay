from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FLEETRELAY_", extra="ignore")

    database_url: str = "sqlite:///./fleetrelay.db"
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_enabled: bool = True
    mqtt_manufacturer: str = "fleetrelay"
    integration_mode: str = "standalone"
    mission_dispatch_url: str = "http://localhost:5000"
    mission_control_url: str = "http://localhost:5001"
    minimum_battery: float = 15.0
    handoff_timeout_seconds: int = 120
    cors_origins: str = "http://localhost:5173,http://localhost:8080"


settings = Settings()
