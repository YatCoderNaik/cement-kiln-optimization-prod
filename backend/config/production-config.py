"""
Production Configuration for Cement Kiln Optimization System
Google Cloud Hackathon - Cloud Native Architecture
"""

try:
    from pydantic_settings import BaseSettings
except ImportError:
    from pydantic import BaseSettings
from functools import lru_cache
import os
from typing import Optional


class ProductionSettings(BaseSettings):
    """Production-ready application settings for Google Cloud deployment"""
    
    # === Database Configuration ===
    database_url: str = "sqlite+aiosqlite:///./data/kiln_optimization.db"
    
    # === Security Configuration ===
    api_key: str = "prod-api-key-secure-2024"
    secret_key: str = "prod-secret-key-secure-2024"
    
    # === Application Configuration ===
    environment: str = "production"
    debug: bool = False
    log_level: str = "INFO"
    
    # === Simulation Parameters ===
    simulation_speed_multiplier: float = 1.0
    max_simulation_duration_s: int = 7200  # 2 hours max for production
    websocket_update_rate_hz: float = 5.0  # Reduced for production efficiency
    
    # === ML Configuration ===
    model_path: str = "./models"
    sac_model_file: str = "sac_kiln_model.zip"
    vec_normalize_file: str = "vec_normalize_stats.pkl"
    
    # === Safety Limits ===
    temperature_min: float = 1300.0  # °C
    temperature_max: float = 1600.0  # °C
    quality_min: float = 0.75
    quality_target: float = 0.90
    
    # === Rate Limits (per minute) ===
    fuel_rate_limit_pct: float = 5.0
    air_rate_limit_pct: float = 8.0
    feed_rate_limit_pct: float = 3.0
    
    # === PostgreSQL Configuration ===
    postgres_host: str = "postgres-service"
    postgres_port: int = 5432
    postgres_db: str = "kiln_optimization"
    postgres_user: str = "kiln_user"
    postgres_password: str = "kiln_secure_password_prod"
    
    # === Google Cloud Configuration ===
    project_id: Optional[str] = None
    vertex_ai_region: str = "asia-south1"
    vertex_ai_endpoint: str = "kiln-sac-endpoint"
    vertex_ai_model_name: str = "cement-kiln-sac"
    
    # === Cloud Storage Configuration ===
    cloud_storage_bucket: Optional[str] = None
    
    # === Monitoring Configuration ===
    enable_monitoring: bool = True
    monitoring_interval_s: int = 60
    
    def get_database_url(self) -> str:
        """
        Get the appropriate database URL based on environment.
        Automatically detects Kubernetes/Cloud environment.
        """
        # Check if we're in Kubernetes (DATABASE_URL or PostgreSQL env vars present)
        if os.getenv("DATABASE_URL") or os.getenv("POSTGRES_HOST"):
            if os.getenv("DATABASE_URL"):
                # Use provided DATABASE_URL but ensure async driver
                db_url = os.getenv("DATABASE_URL")
                if db_url.startswith("postgresql://"):
                    db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
                elif db_url.startswith("postgres://"):
                    db_url = db_url.replace("postgres://", "postgresql+asyncpg://", 1)
                return db_url
            else:
                # Build PostgreSQL URL from environment variables
                host = os.getenv("POSTGRES_HOST", self.postgres_host)
                port = os.getenv("POSTGRES_PORT", str(self.postgres_port))
                db = os.getenv("POSTGRES_DB", self.postgres_db)
                user = os.getenv("POSTGRES_USER", self.postgres_user)
                password = os.getenv("POSTGRES_PASSWORD", self.postgres_password)
                return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{db}"
        else:
            # Default to SQLite for local development
            return self.database_url
    
    def get_google_cloud_config(self) -> dict:
        """Get Google Cloud configuration from environment"""
        return {
            "project_id": os.getenv("PROJECT_ID", self.project_id),
            "vertex_ai_region": os.getenv("VERTEX_AI_REGION", self.vertex_ai_region),
            "vertex_ai_endpoint": os.getenv("VERTEX_AI_ENDPOINT", self.vertex_ai_endpoint),
            "vertex_ai_model_name": os.getenv("VERTEX_AI_MODEL_NAME", self.vertex_ai_model_name),
            "cloud_storage_bucket": os.getenv("CLOUD_STORAGE_BUCKET", self.cloud_storage_bucket),
        }
    
    def is_production(self) -> bool:
        """Check if running in production environment"""
        return self.environment.lower() == "production"
    
    def is_cloud_deployment(self) -> bool:
        """Check if deployed in cloud environment (Kubernetes/GKE)"""
        return (
            os.getenv("KUBERNETES_SERVICE_HOST") is not None or
            os.getenv("DATABASE_URL") is not None or
            os.getenv("PROJECT_ID") is not None
        )
    
    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_production_settings() -> ProductionSettings:
    """Get cached production settings instance"""
    return ProductionSettings()


# Legacy compatibility
get_settings = get_production_settings