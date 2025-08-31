from fastapi import APIRouter, HTTPException, Depends
import logging
from datetime import datetime
import uuid

from app.models.schemas import (
    ManualAdjustmentRequest, ManualAdjustmentResponse,
    AnomalyInjectionRequest, AnomalyInjectionResponse,
    AIControlResponse
)
from app.services.simulation_manager import get_simulation_manager, SimulationManager

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/enable-ai", response_model=AIControlResponse)
async def enable_ai(
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Enable RL agent control"""
    try:
        result = await sim_manager.enable_ai()
        
        if result.get("success"):
            logger.info("AI control enabled")
            return AIControlResponse(
                ai_enabled=True,
                model_version=result.get("model_version"),
                timestamp=datetime.now()
            )
        else:
            raise HTTPException(
                status_code=400, 
                detail=result.get("error", "Failed to enable AI")
            )
            
    except Exception as e:
        logger.error(f"Failed to enable AI: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to enable AI: {str(e)}")

@router.post("/disable-ai", response_model=AIControlResponse)
async def disable_ai(
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Disable RL agent control"""
    try:
        result = await sim_manager.disable_ai()
        
        logger.info("AI control disabled")
        return AIControlResponse(
            ai_enabled=False,
            reason=result.get("reason", "manual_override"),
            timestamp=datetime.now()
        )
        
    except Exception as e:
        logger.error(f"Failed to disable AI: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to disable AI: {str(e)}")

@router.post("/manual-adjustment", response_model=ManualAdjustmentResponse)
async def manual_adjustment(
    request: ManualAdjustmentRequest,
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Apply manual parameter adjustments"""
    try:
        # Validate request
        if not (-20 <= request.fuel_delta_pct <= 20):
            raise HTTPException(status_code=400, detail="Fuel delta must be between -20% and +20%")
        if not (-30 <= request.air_delta_pct <= 30):
            raise HTTPException(status_code=400, detail="Air delta must be between -30% and +30%")
        if not (-10 <= request.feed_delta_pct <= 10):
            raise HTTPException(status_code=400, detail="Feed delta must be between -10% and +10%")
        
        # Apply adjustment
        result = await sim_manager.apply_manual_adjustment(
            fuel_delta_pct=request.fuel_delta_pct,
            air_delta_pct=request.air_delta_pct,
            feed_delta_pct=request.feed_delta_pct,
            reason=request.reason
        )
        
        if result.get("success"):
            logger.info(f"Applied manual adjustment: fuel={request.fuel_delta_pct}%, "
                       f"air={request.air_delta_pct}%, feed={request.feed_delta_pct}%")
            
            return ManualAdjustmentResponse(
                applied=True,
                values=result.get("new_values", {}),
                previous_values=result.get("previous_values", {}),
                timestamp=datetime.now()
            )
        else:
            raise HTTPException(
                status_code=400,
                detail=result.get("error", "Failed to apply adjustment")
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to apply manual adjustment: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to apply adjustment: {str(e)}")

@router.post("/inject-anomaly", response_model=AnomalyInjectionResponse)
async def inject_anomaly(
    request: AnomalyInjectionRequest,
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Inject anomaly into simulation"""
    try:
        # Validate request
        if not (0.1 <= request.severity <= 1.0):
            raise HTTPException(status_code=400, detail="Severity must be between 0.1 and 1.0")
        if request.duration_s and not (10 <= request.duration_s <= 300):
            raise HTTPException(status_code=400, detail="Duration must be between 10 and 300 seconds")
        
        # Generate anomaly ID
        anomaly_id = f"{request.type.value}_{uuid.uuid4().hex[:8]}"
        
        # Inject anomaly
        result = await sim_manager.inject_anomaly(
            anomaly_id=anomaly_id,
            anomaly_type=request.type,
            severity=request.severity,
            duration_s=request.duration_s or 60
        )
        
        if result.get("success"):
            logger.info(f"Injected anomaly {anomaly_id}: type={request.type.value}, "
                       f"severity={request.severity}")
            
            return AnomalyInjectionResponse(
                anomaly_id=anomaly_id,
                triggered=True,
                estimated_duration_s=request.duration_s or 60,
                timestamp=datetime.now()
            )
        else:
            raise HTTPException(
                status_code=400,
                detail=result.get("error", "Failed to inject anomaly")
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to inject anomaly: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to inject anomaly: {str(e)}")

@router.get("/ai-status")
async def get_ai_status(
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Get current AI control status"""
    try:
        status = await sim_manager.get_ai_status()
        return {
            "ai_enabled": status.get("enabled", False),
            "model_version": status.get("model_version"),
            "last_action": status.get("last_action"),
            "safety_interventions": status.get("safety_interventions", 0),
            "uptime_s": status.get("uptime_s", 0)
        }
        
    except Exception as e:
        logger.error(f"Failed to get AI status: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get AI status: {str(e)}")

@router.get("/active-anomalies")
async def get_active_anomalies(
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Get currently active anomalies"""
    try:
        anomalies = await sim_manager.get_active_anomalies()
        return {"anomalies": anomalies}
        
    except Exception as e:
        logger.error(f"Failed to get active anomalies: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get anomalies: {str(e)}")