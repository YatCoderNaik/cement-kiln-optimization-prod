try:
    from pydantic_settings import BaseSettings
except ImportError:
    # Fallback for older Pydantic versions
    from pydantic import BaseSettings
from functools import lru_cache
import os

class Settings(BaseSettings):
    """Application settings"""
    
    # Database
    database_url: str = "sqlite+aiosqlite:///./data/kiln_optimization.db"
    
    # API Security
    api_key: str = "dev-api-key-change-in-production"
    secret_key: str = "dev-secret-key-change-in-production"
    
    # Simulation
    simulation_speed_multiplier: float = 1.0
    max_simulation_duration_s: int = 3600  # 1 hour max
    websocket_update_rate_hz: float = 10.0
    
    # ML Model paths
    model_path: str = "./models"
    sac_model_file: str = "sac_kiln_model.zip"
    vec_normalize_file: str = "vec_normalize_stats.pkl"
    
    # Safety limits
    temperature_min: float = 1300.0  # °C
    temperature_max: float = 1600.0  # °C
    quality_min: float = 0.75
    quality_target: float = 0.90
    
    # Rate limits (per minute)
    fuel_rate_limit_pct: float = 5.0
    air_rate_limit_pct: float = 8.0
    feed_rate_limit_pct: float = 3.0
    
    # Environment
    environment: str = "development"
    debug: bool = True
    
    # Cloud/Kubernetes specific settings
    postgres_host: str = "postgres-service"
    postgres_port: int = 5432
    postgres_db: str = "kiln_optimization"
    postgres_user: str = "kiln_user"
    postgres_password: str = "kiln_password"
    
    def get_database_url(self) -> str:
        """Get the appropriate database URL based on environment"""
        # Check if we're in Kubernetes (presence of PostgreSQL environment)
        if os.getenv("POSTGRES_HOST") or os.getenv("DATABASE_URL"):
            # Use PostgreSQL with asyncpg for async operations
            if os.getenv("DATABASE_URL"):
                # Use provided DATABASE_URL but ensure it uses asyncpg
                db_url = os.getenv("DATABASE_URL")
                if db_url.startswith("postgresql://"):
                    db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
                elif db_url.startswith("postgres://"):
                    db_url = db_url.replace("postgres://", "postgresql+asyncpg://", 1)
                return db_url
            else:
                # Build PostgreSQL URL from components
                host = os.getenv("POSTGRES_HOST", self.postgres_host)
                port = os.getenv("POSTGRES_PORT", self.postgres_port)
                db = os.getenv("POSTGRES_DB", self.postgres_db)
                user = os.getenv("POSTGRES_USER", self.postgres_user)
                password = os.getenv("POSTGRES_PASSWORD", self.postgres_password)
                return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{db}"
        else:
            # Default to SQLite for local development
            return self.database_url
    
    class Config:
        env_file = ".env"

@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()