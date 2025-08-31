from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import event
import aiosqlite
import asyncio
from contextlib import asynccontextmanager
import logging
import os

from app.models.database import Base
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Global engine and session factory
engine = None
AsyncSessionLocal = None

def sqlite_pragma_on_connect(dbapi_connection, connection_record):
    """Apply SQLite optimizations on connection"""
    cursor = dbapi_connection.cursor()
    
    # WAL mode for better concurrency
    cursor.execute("PRAGMA journal_mode=WAL")
    
    # Performance optimizations
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA cache_size=-20000")  # 20MB cache
    cursor.execute("PRAGMA temp_store=memory")
    cursor.execute("PRAGMA mmap_size=268435456")  # 256MB mmap
    
    # Foreign key enforcement
    cursor.execute("PRAGMA foreign_keys=ON")
    
    cursor.close()

async def init_db():
    """Initialize database with optimizations"""
    global engine, AsyncSessionLocal
    
    # Get the appropriate database URL
    db_url = settings.get_database_url()
    logger.info(f"Initializing database with URL: {db_url.split('@')[0]}@***")
    
    # Ensure data directory exists for SQLite
    if "sqlite" in db_url:
        os.makedirs("./data", exist_ok=True)
    
    # Create async engine with appropriate settings
    if "sqlite" in db_url:
        # SQLite configuration
        engine = create_async_engine(
            db_url,
            poolclass=StaticPool,
            connect_args={
                "check_same_thread": False,
            },
            echo=settings.debug,
        )
        # Add pragma event listener for SQLite
        event.listen(engine.sync_engine, "connect", sqlite_pragma_on_connect)
    else:
        # PostgreSQL configuration
        engine = create_async_engine(
            db_url,
            echo=settings.debug,
            pool_pre_ping=True,
            pool_recycle=300,
        )
    
    # Create session factory
    AsyncSessionLocal = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    logger.info("Database initialized with WAL mode and optimizations")

async def close_db():
    """Close database connections"""
    global engine
    if engine:
        await engine.dispose()
        logger.info("Database connections closed")

@asynccontextmanager
async def get_db():
    """Async database session context manager"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

class BatchWriter:
    """Async batch writer for high-frequency data insertion"""
    
    def __init__(self, batch_size=500, flush_interval_ms=250):
        self.batch_size = batch_size
        self.flush_interval_ms = flush_interval_ms
        self.buffer = []
        self.lock = asyncio.Lock()
        self.last_flush = asyncio.get_event_loop().time()
        
    async def add_metric(self, metric_data):
        """Add metric to batch buffer"""
        async with self.lock:
            self.buffer.append(metric_data)
            
            current_time = asyncio.get_event_loop().time()
            should_flush = (
                len(self.buffer) >= self.batch_size or
                (current_time - self.last_flush) * 1000 >= self.flush_interval_ms
            )
            
            if should_flush:
                await self._flush_buffer()
    
    async def _flush_buffer(self):
        """Flush buffer to database"""
        if not self.buffer:
            return
            
        try:
            async with get_db() as session:
                session.add_all(self.buffer)
                await session.commit()
                
            logger.debug(f"Flushed {len(self.buffer)} metrics to database")
            self.buffer.clear()
            self.last_flush = asyncio.get_event_loop().time()
            
        except Exception as e:
            logger.error(f"Error flushing metrics batch: {e}")
            # Keep buffer for retry
    
    async def force_flush(self):
        """Force flush all pending data"""
        async with self.lock:
            await self._flush_buffer()

# Global batch writer instance
batch_writer = BatchWriter()

async def get_batch_writer():
    """Get the global batch writer instance"""
    return batch_writer