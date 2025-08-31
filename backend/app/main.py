from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import asyncio
import logging
from datetime import datetime
from contextlib import asynccontextmanager

from app.api import simulation, control, data, websocket
from app.core.database import init_db, close_db
from app.core.config import get_settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    logger.info("Starting Kiln Optimization Backend...")
    await init_db()
    logger.info("Database initialized")
    
    # Pre-warm ML components to avoid startup delays during API calls
    logger.info("Starting ML component pre-warming...")
    
    async def init_agent_async():
        """Initialize agent asynchronously"""
        try:
            def init_agent():
                from app.ml.sac_agent import get_agent
                agent = get_agent()
                logger.info(f"Agent pre-warmed: trained={agent.is_trained}")
                return agent
            
            # Initialize agent in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, init_agent)
            logger.info("ML components pre-warmed successfully")
        except Exception as e:
            logger.warning(f"Failed to pre-warm ML components: {e}")
            logger.info("ML components will initialize on first use")
    
    # Start ML initialization as background task (don't await it)
    ml_task = asyncio.create_task(init_agent_async())
    
    yield
    
    # Shutdown
    logger.info("Shutting down backend...")
    # Cancel ML initialization if still running
    if not ml_task.done():
        ml_task.cancel()
    await close_db()

app = FastAPI(
    title="Kiln Optimization API",
    description="Autonomous kiln optimization system with SAC reinforcement learning",
    version="1.0.0",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(simulation.router, prefix="/api/simulation", tags=["simulation"])
app.include_router(control.router, prefix="/api/control", tags=["control"])
app.include_router(data.router, prefix="/api/data", tags=["data"])
app.include_router(websocket.router, prefix="/ws", tags=["websocket"])

@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "Kiln Optimization API", "version": "1.0.0"}

@app.get("/api/debug/ml-status")
async def ml_status():
    """Debug endpoint to check ML component status"""
    try:
        from app.ml.sac_agent import _agent_instance, get_agent
        
        status = {
            "agent_instance_exists": _agent_instance is not None,
            "agent_trained": None,
            "agent_model_exists": None,
            "global_agent_accessible": False
        }
        
        if _agent_instance:
            status["agent_trained"] = _agent_instance.is_trained
            status["agent_model_exists"] = _agent_instance.model is not None
        
        # Test if we can get agent
        try:
            agent = get_agent()
            status["global_agent_accessible"] = True
            status["agent_trained"] = agent.is_trained if agent else None
        except Exception as e:
            status["get_agent_error"] = str(e)
        
        return status
    except Exception as e:
        return {"error": str(e)}

@app.get("/ping")
async def ping():
    """Simple ping endpoint for connectivity testing"""
    return {"status": "ok", "timestamp": datetime.now().isoformat()}

@app.get("/health")
async def health_check():
    """Health check endpoint with ML component status"""
    health_status = {
        "status": "healthy",
        "service": "kiln-optimization-backend",
        "timestamp": datetime.now().isoformat(),
        "components": {
            "database": "ok",
            "ml_agent": "unknown"
        }
    }
    
    # Check ML agent status (non-blocking)
    try:
        from app.ml.sac_agent import _agent_instance
        if _agent_instance is not None:
            health_status["components"]["ml_agent"] = "ready" if _agent_instance.is_trained else "initializing"
        else:
            health_status["components"]["ml_agent"] = "not_initialized"
    except Exception as e:
        health_status["components"]["ml_agent"] = f"error: {str(e)[:50]}"
    
    return health_status

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler"""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "type": type(exc).__name__}
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)