from fastapi import APIRouter, HTTPException, Depends, Query, Response
from fastapi.responses import FileResponse
import logging
from datetime import datetime
from typing import Optional, List
import csv
import json
import os
from io import StringIO

from app.models.schemas import (
    CurrentMetricsResponse, TimeSeriesResponse, ExportResponse
)
from app.services.simulation_manager import get_simulation_manager, SimulationManager
from app.services.data_service import get_data_service, DataService

logger = logging.getLogger(__name__)
router = APIRouter()

@router.get("/current-metrics", response_model=CurrentMetricsResponse)
async def get_current_metrics(
    sim_manager: SimulationManager = Depends(get_simulation_manager)
):
    """Get single snapshot of latest KPIs"""
    try:
        metrics = await sim_manager.get_current_metrics()
        
        if not metrics:
            raise HTTPException(status_code=404, detail="No current metrics available")
        
        return CurrentMetricsResponse(
            session_id=metrics["session_id"],
            sim_time=metrics["sim_time"],
            energy=metrics["energy"],
            temperature=metrics["temperature"],
            quality=metrics["quality"],
            fuel_flow=metrics["fuel_flow"],
            air_flow=metrics["air_flow"],
            feed_rate=metrics["feed_rate"],
            timestamp=metrics["timestamp"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get current metrics: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get metrics: {str(e)}")

@router.get("/time-series", response_model=TimeSeriesResponse)
async def get_time_series(
    from_time: Optional[datetime] = Query(None, description="Start time (ISO format)"),
    to_time: Optional[datetime] = Query(None, description="End time (ISO format)"),
    fields: Optional[str] = Query("energy,temperature,quality", description="Comma-separated field names"),
    limit: Optional[int] = Query(1000, le=5000, description="Maximum number of records"),
    session_id: Optional[str] = Query(None, description="Filter by session ID"),
    data_service: DataService = Depends(get_data_service)
):
    """Get historical time-series data with filtering"""
    try:
        # Parse fields
        field_list = [f.strip() for f in fields.split(",") if f.strip()]
        if not field_list:
            field_list = ["energy", "temperature", "quality"]
        
        # Get data
        result = await data_service.get_time_series(
            from_time=from_time,
            to_time=to_time,
            fields=field_list,
            limit=limit,
            session_id=session_id
        )
        
        return TimeSeriesResponse(
            data=result["data"],
            count=result["count"],
            fields=result["fields"],
            session_id=result.get("session_id", "")
        )
        
    except Exception as e:
        logger.error(f"Failed to get time series data: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get time series: {str(e)}")

@router.get("/sessions")
async def get_sessions(
    limit: Optional[int] = Query(50, le=100),
    data_service: DataService = Depends(get_data_service)
):
    """Get list of simulation sessions"""
    try:
        sessions = await data_service.get_sessions(limit=limit)
        return {"sessions": sessions}
        
    except Exception as e:
        logger.error(f"Failed to get sessions: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get sessions: {str(e)}")

@router.get("/export-session")
async def export_session(
    session_id: str = Query(..., description="Session ID to export"),
    format: str = Query("csv", description="Export format (csv or json)"),
    data_service: DataService = Depends(get_data_service)
):
    """Export session data as CSV or JSON file"""
    try:
        if format not in ["csv", "json"]:
            raise HTTPException(status_code=400, detail="Format must be 'csv' or 'json'")
        
        # Get session data
        session_data = await data_service.export_session_data(session_id)
        
        if not session_data:
            raise HTTPException(status_code=404, detail="Session not found")
        
        # Create temporary file
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"kiln_session_{session_id}_{timestamp}.{format}"
        filepath = f"./data/exports/{filename}"
        
        # Ensure export directory exists
        os.makedirs("./data/exports", exist_ok=True)
        
        if format == "csv":
            await _export_to_csv(session_data, filepath)
        else:  # json
            await _export_to_json(session_data, filepath)
        
        # Return file
        return FileResponse(
            path=filepath,
            media_type='application/octet-stream',
            filename=filename,
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to export session: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to export session: {str(e)}")

@router.get("/export-current")
async def export_current_session(
    format: str = Query("csv", description="Export format (csv or json)"),
    sim_manager: SimulationManager = Depends(get_simulation_manager),
    data_service: DataService = Depends(get_data_service)
):
    """Export current active session data"""
    try:
        # Get current session
        status = await sim_manager.get_status()
        session_id = status.get("session_id")
        
        if not session_id:
            raise HTTPException(status_code=400, detail="No active session")
        
        # Redirect to export_session
        return await export_session(session_id=session_id, format=format, data_service=data_service)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to export current session: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to export current session: {str(e)}")

@router.get("/statistics")
async def get_statistics(
    session_id: Optional[str] = Query(None, description="Session ID for statistics"),
    data_service: DataService = Depends(get_data_service)
):
    """Get statistical analysis of session data"""
    try:
        stats = await data_service.get_session_statistics(session_id)
        return {"statistics": stats}
        
    except Exception as e:
        logger.error(f"Failed to get statistics: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get statistics: {str(e)}")

@router.get("/ai-explanations")
async def get_ai_explanations(
    session_id: Optional[str] = Query(None, description="Session ID for explanations"),
    limit: Optional[int] = Query(50, le=200),
    data_service: DataService = Depends(get_data_service)
):
    """Get AI explanation logs"""
    try:
        explanations = await data_service.get_ai_explanations(
            session_id=session_id,
            limit=limit
        )
        return {"explanations": explanations}
        
    except Exception as e:
        logger.error(f"Failed to get AI explanations: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get explanations: {str(e)}")

async def _export_to_csv(session_data: dict, filepath: str):
    """Export session data to CSV format"""
    metrics = session_data.get("metrics", [])
    
    if not metrics:
        raise ValueError("No metrics data to export")
    
    # Write CSV
    with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
        if metrics:
            fieldnames = list(metrics[0].keys())
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(metrics)

async def _export_to_json(session_data: dict, filepath: str):
    """Export session data to JSON format"""
    with open(filepath, 'w', encoding='utf-8') as jsonfile:
        json.dump(session_data, jsonfile, indent=2, default=str)

@router.delete("/cleanup-exports")
async def cleanup_export_files():
    """Cleanup old export files (admin endpoint)"""
    try:
        export_dir = "./data/exports"
        if not os.path.exists(export_dir):
            return {"message": "Export directory does not exist"}
        
        # Remove files older than 24 hours
        import time
        current_time = time.time()
        removed_count = 0
        
        for filename in os.listdir(export_dir):
            filepath = os.path.join(export_dir, filename)
            if os.path.isfile(filepath):
                file_age = current_time - os.path.getctime(filepath)
                if file_age > 86400:  # 24 hours
                    os.remove(filepath)
                    removed_count += 1
        
        return {"message": f"Removed {removed_count} old export files"}
        
    except Exception as e:
        logger.error(f"Failed to cleanup exports: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to cleanup: {str(e)}")