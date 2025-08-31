import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func, desc, and_, or_
import json
import numpy as np

from app.models.database import Session, Metric, AIAction, Anomaly
from app.core.database import get_db

logger = logging.getLogger(__name__)

class DataService:
    """Service for data access and analytics"""
    
    async def get_time_series(
        self,
        from_time: Optional[datetime] = None,
        to_time: Optional[datetime] = None,
        fields: List[str] = None,
        limit: int = 1000,
        session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Get time-series data with filtering"""
        
        async with get_db() as db:
            query = select(Metric)
            
            # Apply filters
            conditions = []
            
            if session_id:
                conditions.append(Metric.session_id == session_id)
            
            if from_time:
                conditions.append(Metric.timestamp >= from_time)
            
            if to_time:
                conditions.append(Metric.timestamp <= to_time)
            
            if conditions:
                query = query.where(and_(*conditions))
            
            # Order and limit
            query = query.order_by(desc(Metric.timestamp)).limit(limit)
            
            result = await db.execute(query)
            metrics = result.scalars().all()
            
            # Convert to list of dictionaries
            data = []
            for metric in reversed(metrics):  # Reverse to get chronological order
                row = {
                    "timestamp": metric.timestamp.isoformat(),
                    "sim_time": metric.sim_time,
                    "session_id": metric.session_id
                }
                
                # Add requested fields
                if not fields:
                    fields = ["energy", "temperature", "quality", "fuel_flow", "air_flow", "feed_rate"]
                
                for field in fields:
                    if field == "energy":
                        row["energy"] = metric.energy_consumption
                    elif field == "temperature":
                        row["temperature"] = metric.temperature
                    elif field == "quality":
                        row["quality"] = metric.clinker_quality
                    elif field == "fuel_flow":
                        row["fuel_flow"] = metric.fuel_flow
                    elif field == "air_flow":
                        row["air_flow"] = metric.air_flow
                    elif field == "feed_rate":
                        row["feed_rate"] = metric.feed_rate
                    elif field == "ai_enabled":
                        row["ai_enabled"] = metric.ai_enabled
                
                data.append(row)
            
            return {
                "data": data,
                "count": len(data),
                "fields": fields,
                "session_id": session_id or ""
            }
    
    async def get_sessions(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get list of simulation sessions"""
        
        async with get_db() as db:
            query = select(Session).order_by(desc(Session.start_time)).limit(limit)
            result = await db.execute(query)
            sessions = result.scalars().all()
            
            session_list = []
            for session in sessions:
                session_data = {
                    "id": session.id,
                    "start_time": session.start_time.isoformat(),
                    "end_time": session.end_time.isoformat() if session.end_time else None,
                    "scenario": session.scenario,
                    "seed": session.seed,
                    "model_version": session.model_version,
                    "baseline_energy": session.baseline_energy,
                    "notes": session.notes
                }
                
                # Calculate duration
                if session.end_time:
                    duration = (session.end_time - session.start_time).total_seconds()
                    session_data["duration_s"] = duration
                
                session_list.append(session_data)
            
            return session_list
    
    async def export_session_data(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Export complete session data"""
        
        async with get_db() as db:
            # Get session info
            session_result = await db.execute(select(Session).where(Session.id == session_id))
            session = session_result.scalar_one_or_none()
            
            if not session:
                return None
            
            # Get metrics
            metrics_result = await db.execute(
                select(Metric)
                .where(Metric.session_id == session_id)
                .order_by(Metric.timestamp)
            )
            metrics = metrics_result.scalars().all()
            
            # Get AI actions
            actions_result = await db.execute(
                select(AIAction)
                .where(AIAction.session_id == session_id)
                .order_by(AIAction.timestamp)
            )
            ai_actions = actions_result.scalars().all()
            
            # Get anomalies
            anomalies_result = await db.execute(
                select(Anomaly)
                .where(Anomaly.session_id == session_id)
                .order_by(Anomaly.timestamp)
            )
            anomalies = anomalies_result.scalars().all()
            
            # Convert to exportable format
            export_data = {
                "session": {
                    "id": session.id,
                    "start_time": session.start_time.isoformat(),
                    "end_time": session.end_time.isoformat() if session.end_time else None,
                    "scenario": session.scenario,
                    "seed": session.seed,
                    "model_version": session.model_version,
                    "baseline_energy": session.baseline_energy,
                    "notes": session.notes
                },
                "metrics": [
                    {
                        "timestamp": metric.timestamp.isoformat(),
                        "sim_time": metric.sim_time,
                        "energy_consumption": metric.energy_consumption,
                        "temperature": metric.temperature,
                        "clinker_quality": metric.clinker_quality,
                        "fuel_flow": metric.fuel_flow,
                        "air_flow": metric.air_flow,
                        "feed_rate": metric.feed_rate,
                        "ai_enabled": metric.ai_enabled,
                        "ai_action": json.loads(metric.ai_action_json) if metric.ai_action_json else None
                    }
                    for metric in metrics
                ],
                "ai_actions": [
                    {
                        "timestamp": action.timestamp.isoformat(),
                        "sim_time": action.sim_time,
                        "action_type": action.action_type,
                        "action_values": json.loads(action.action_values) if action.action_values else {},
                        "explanation": action.explanation,
                        "confidence_score": action.confidence_score,
                        "counterfactual": json.loads(action.counterfactual) if action.counterfactual else {},
                        "top_features": json.loads(action.top_features) if action.top_features else []
                    }
                    for action in ai_actions
                ],
                "anomalies": [
                    {
                        "timestamp": anomaly.timestamp.isoformat(),
                        "sim_time": anomaly.sim_time,
                        "type": anomaly.type,
                        "severity": anomaly.severity,
                        "duration_s": anomaly.duration_s,
                        "active": anomaly.active,
                        "recovery_actions": json.loads(anomaly.recovery_actions) if anomaly.recovery_actions else {}
                    }
                    for anomaly in anomalies
                ]
            }
            
            return export_data
    
    async def get_session_statistics(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Get statistical analysis of session data"""
        
        async with get_db() as db:
            query = select(Metric)
            
            if session_id:
                query = query.where(Metric.session_id == session_id)
            
            result = await db.execute(query)
            metrics = result.scalars().all()
            
            if not metrics:
                return {"error": "No data found"}
            
            # Separate AI and baseline periods
            ai_metrics = [m for m in metrics if m.ai_enabled]
            baseline_metrics = [m for m in metrics if not m.ai_enabled]
            
            stats = {
                "total_samples": len(metrics),
                "ai_samples": len(ai_metrics),
                "baseline_samples": len(baseline_metrics),
                "session_id": session_id
            }
            
            # Calculate statistics for each period
            if baseline_metrics:
                baseline_energy = [m.energy_consumption for m in baseline_metrics]
                stats["baseline"] = {
                    "energy_mean": np.mean(baseline_energy),
                    "energy_std": np.std(baseline_energy),
                    "energy_min": np.min(baseline_energy),
                    "energy_max": np.max(baseline_energy)
                }
            
            if ai_metrics:
                ai_energy = [m.energy_consumption for m in ai_metrics]
                ai_quality = [m.clinker_quality for m in ai_metrics]
                ai_temp = [m.temperature for m in ai_metrics]
                
                stats["ai_optimized"] = {
                    "energy_mean": np.mean(ai_energy),
                    "energy_std": np.std(ai_energy),
                    "energy_min": np.min(ai_energy),
                    "energy_max": np.max(ai_energy),
                    "quality_mean": np.mean(ai_quality),
                    "quality_std": np.std(ai_quality),
                    "temperature_mean": np.mean(ai_temp),
                    "temperature_std": np.std(ai_temp)
                }
                
                # Calculate improvement if both periods exist
                if baseline_metrics:
                    baseline_mean = stats["baseline"]["energy_mean"]
                    ai_mean = stats["ai_optimized"]["energy_mean"]
                    improvement_pct = ((baseline_mean - ai_mean) / baseline_mean) * 100
                    
                    stats["improvement"] = {
                        "energy_savings_pct": improvement_pct,
                        "energy_savings_absolute": baseline_mean - ai_mean,
                        "quality_maintained": np.mean(ai_quality) >= 0.90
                    }
            
            return stats
    
    async def get_ai_explanations(
        self,
        session_id: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get AI explanation logs"""
        
        async with get_db() as db:
            query = select(AIAction)
            
            if session_id:
                query = query.where(AIAction.session_id == session_id)
            
            query = query.order_by(desc(AIAction.timestamp)).limit(limit)
            
            result = await db.execute(query)
            actions = result.scalars().all()
            
            explanations = []
            for action in actions:
                explanation = {
                    "timestamp": action.timestamp.isoformat(),
                    "sim_time": action.sim_time,
                    "action_type": action.action_type,
                    "explanation": action.explanation,
                    "confidence_score": action.confidence_score,
                    "session_id": action.session_id
                }
                
                # Parse JSON fields
                if action.action_values:
                    explanation["action_values"] = json.loads(action.action_values)
                
                if action.counterfactual:
                    explanation["counterfactual"] = json.loads(action.counterfactual)
                
                if action.top_features:
                    explanation["top_features"] = json.loads(action.top_features)
                
                explanations.append(explanation)
            
            return explanations
    
    async def get_anomaly_history(
        self,
        session_id: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get anomaly history"""
        
        async with get_db() as db:
            query = select(Anomaly)
            
            if session_id:
                query = query.where(Anomaly.session_id == session_id)
            
            query = query.order_by(desc(Anomaly.timestamp)).limit(limit)
            
            result = await db.execute(query)
            anomalies = result.scalars().all()
            
            anomaly_list = []
            for anomaly in anomalies:
                anomaly_data = {
                    "id": anomaly.id,
                    "timestamp": anomaly.timestamp.isoformat(),
                    "sim_time": anomaly.sim_time,
                    "type": anomaly.type,
                    "severity": anomaly.severity,
                    "duration_s": anomaly.duration_s,
                    "active": anomaly.active,
                    "session_id": anomaly.session_id
                }
                
                if anomaly.recovery_actions:
                    anomaly_data["recovery_actions"] = json.loads(anomaly.recovery_actions)
                
                anomaly_list.append(anomaly_data)
            
            return anomaly_list
    
    async def get_performance_metrics(
        self,
        session_id: Optional[str] = None,
        time_window_minutes: int = 30
    ) -> Dict[str, Any]:
        """Get recent performance metrics"""
        
        cutoff_time = datetime.now() - timedelta(minutes=time_window_minutes)
        
        async with get_db() as db:
            query = select(Metric).where(Metric.timestamp >= cutoff_time)
            
            if session_id:
                query = query.where(Metric.session_id == session_id)
            
            result = await db.execute(query)
            metrics = result.scalars().all()
            
            if not metrics:
                return {"error": "No recent data"}
            
            # Calculate KPIs
            recent_energy = [m.energy_consumption for m in metrics]
            recent_quality = [m.clinker_quality for m in metrics]
            recent_temp = [m.temperature for m in metrics]
            
            performance = {
                "time_window_minutes": time_window_minutes,
                "sample_count": len(metrics),
                "energy": {
                    "current": recent_energy[-1] if recent_energy else 0,
                    "average": np.mean(recent_energy),
                    "trend": self._calculate_trend(recent_energy)
                },
                "quality": {
                    "current": recent_quality[-1] if recent_quality else 0,
                    "average": np.mean(recent_quality),
                    "min": np.min(recent_quality)
                },
                "temperature": {
                    "current": recent_temp[-1] if recent_temp else 0,
                    "average": np.mean(recent_temp),
                    "stability": np.std(recent_temp)
                }
            }
            
            return performance
    
    def _calculate_trend(self, values: List[float]) -> str:
        """Calculate simple trend from values"""
        if len(values) < 2:
            return "stable"
        
        # Simple linear regression slope
        x = np.arange(len(values))
        slope = np.polyfit(x, values, 1)[0]
        
        if slope > 0.1:
            return "increasing"
        elif slope < -0.1:
            return "decreasing"
        else:
            return "stable"

# Global data service instance
_data_service = None

def get_data_service() -> DataService:
    """Get global data service instance"""
    global _data_service
    
    if _data_service is None:
        _data_service = DataService()
    
    return _data_service