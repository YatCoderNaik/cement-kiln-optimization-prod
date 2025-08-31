from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import JSONResponse
import asyncio
import logging
import uuid
import hashlib
from datetime import datetime
from typing import Optional, Dict, Any

from app.models.schemas import (
    SimulationStartRequest, SimulationStartResponse, SimulationStatusResponse
)
from app.core.config import get_settings
from app.services.simulation_manager import get_simulation_manager, SimulationManager

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/start", response_model=SimulationStartResponse)
async def start_simulation(
    request: SimulationStartRequest,
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Start a new simulation session"""
    try:
        # Generate session ID
        session_id = f"s-{str(uuid.uuid4())[:8]}"
        
        # Create config hash for reproducibility
        config_str = str(sorted((request.config or {}).items()))
        config_hash = hashlib.md5(config_str.encode()).hexdigest()[:8]
        
        # Start simulation
        initial_state = await sim_manager.start_simulation(
            session_id=session_id,
            config=request.config,
            seed=request.seed,
            scenario=request.scenario or "baseline"
        )
        
        logger.info(f"Started simulation session {session_id}")
        
        return SimulationStartResponse(
            status="started",
            session_id=session_id,
            config_hash=config_hash,
            initial_state={
                "temperature": initial_state.temperature,
                "energy": initial_state.energy,
                "quality": initial_state.quality,
                "fuel_flow": initial_state.fuel_flow,
                "air_flow": initial_state.air_flow,
                "feed_rate": initial_state.feed_rate
            }
        )
        
    except Exception as e:
        logger.error(f"Failed to start simulation: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start simulation: {str(e)}")

@router.post("/stop")
async def stop_simulation(
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Stop current simulation"""
    try:
        result = await sim_manager.stop_simulation()
        
        if result:
            logger.info(f"Stopped simulation session {result.get('session_id')}")
            return {
                "status": "stopped",
                "duration_s": result.get("duration_s", 0),
                "session_id": result.get("session_id")
            }
        else:
            return {"status": "no_active_simulation"}
            
    except Exception as e:
        logger.error(f"Failed to stop simulation: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to stop simulation: {str(e)}")

@router.post("/reset")
async def reset_simulation(
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Reset to new session with same configuration"""
    try:
        result = await sim_manager.reset_simulation()
        
        if result:
            logger.info(f"Reset simulation to new session {result.get('session_id')}")
            return {
                "status": "reset",
                "session_id": result.get("session_id"),
                "initial_state": result.get("initial_state", {})
            }
        else:
            raise HTTPException(status_code=400, detail="No active simulation to reset")
            
    except Exception as e:
        logger.error(f"Failed to reset simulation: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to reset simulation: {str(e)}")

@router.get("/status", response_model=SimulationStatusResponse)
async def get_simulation_status(
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Get current simulation status"""
    try:
        status = await sim_manager.get_status()
        
        return SimulationStatusResponse(
            running=status.get("running", False),
            session_id=status.get("session_id"),
            sim_time=status.get("sim_time", 0.0),
            uptime=status.get("uptime", 0.0),
            ai_enabled=status.get("ai_enabled", False),
            speed_multiplier=status.get("speed_multiplier", 1.0),
            status=status.get("status", "stopped")
        )
        
    except Exception as e:
        logger.error(f"Failed to get simulation status: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get status: {str(e)}")