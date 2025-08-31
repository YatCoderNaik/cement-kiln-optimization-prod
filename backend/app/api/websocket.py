from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from fastapi.websockets import WebSocketState
import asyncio
import logging
import json
from datetime import datetime
from typing import Dict, Set, Any
from dataclasses import asdict

from app.models.schemas import MetricsUpdateEvent, AIExplanationEvent, AnomalyAlertEvent
from app.services.simulation_manager import get_simulation_manager, SimulationManager
from app.core.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

class ConnectionManager:
    """Manage WebSocket connections and broadcasting"""
    
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.connection_count = 0
    
    async def connect(self, websocket: WebSocket, client_id: str):
        """Accept and store WebSocket connection"""
        await websocket.accept()
        self.active_connections[client_id] = websocket
        self.connection_count += 1
        logger.info(f"WebSocket connected: {client_id} (total: {self.connection_count})")
    
    def disconnect(self, client_id: str):
        """Remove WebSocket connection"""
        if client_id in self.active_connections:
            del self.active_connections[client_id]
            self.connection_count -= 1
            logger.info(f"WebSocket disconnected: {client_id} (remaining: {self.connection_count})")
    
    async def send_personal_message(self, message: dict, client_id: str):
        """Send message to specific client"""
        if client_id in self.active_connections:
            websocket = self.active_connections[client_id]
            try:
                await websocket.send_text(json.dumps(message))
            except Exception as e:
                logger.error(f"Failed to send message to {client_id}: {e}")
                self.disconnect(client_id)
    
    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients"""
        if not self.active_connections:
            return
        
        message_text = json.dumps(message)
        disconnected_clients = []
        
        for client_id, websocket in self.active_connections.items():
            try:
                if websocket.client_state == WebSocketState.CONNECTED:
                    await websocket.send_text(message_text)
                else:
                    disconnected_clients.append(client_id)
            except Exception as e:
                logger.error(f"Failed to broadcast to {client_id}: {e}")
                disconnected_clients.append(client_id)
        
        # Clean up disconnected clients
        for client_id in disconnected_clients:
            self.disconnect(client_id)

# Global connection manager
manager = ConnectionManager()

class RealtimeUpdater:
    """Handle real-time updates at controlled frequency"""
    
    def __init__(self, connection_manager: ConnectionManager):
        self.manager = connection_manager
        self.update_rate = settings.websocket_update_rate_hz
        self.is_running = False
        self.update_task = None
        
    async def start(self):
        """Start the update loop"""
        if self.is_running:
            return
        
        self.is_running = True
        self.update_task = asyncio.create_task(self._update_loop())
        logger.info(f"Started real-time updater at {self.update_rate} Hz")
    
    async def stop(self):
        """Stop the update loop"""
        self.is_running = False
        if self.update_task:
            self.update_task.cancel()
            try:
                await self.update_task
            except asyncio.CancelledError:
                pass
        logger.info("Stopped real-time updater")
    
    async def _update_loop(self):
        """Main update loop running at specified frequency"""
        update_interval = 1.0 / self.update_rate
        
        while self.is_running:
            try:
                # Get simulation manager
                sim_manager = get_simulation_manager()
                
                # Check if simulation is running
                status = await sim_manager.get_status()
                if not status.get("running"):
                    await asyncio.sleep(1.0)  # Check less frequently when not running
                    continue
                
                # Get current metrics
                metrics = await sim_manager.get_current_metrics()
                if metrics:
                    # Create metrics update event
                    event = self._create_metrics_update_event(metrics, status)
                    await self.manager.broadcast(event)
                
                # Check for AI explanations
                ai_explanation = await sim_manager.get_latest_ai_explanation()
                if ai_explanation:
                    explanation_event = self._create_ai_explanation_event(ai_explanation)
                    await self.manager.broadcast(explanation_event)
                
                # Check for anomaly alerts
                active_anomalies = await sim_manager.get_active_anomalies()
                for anomaly in active_anomalies.values():
                    if anomaly.get("recently_triggered"):  # Only send new anomalies
                        alert_event = self._create_anomaly_alert_event(anomaly)
                        await self.manager.broadcast(alert_event)
                
                await asyncio.sleep(update_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in update loop: {e}")
                await asyncio.sleep(1.0)
    
    def _create_metrics_update_event(self, metrics: Dict, status: Dict) -> Dict:
        """Create metrics_update WebSocket event"""
        # Calculate constraint margins
        temp_margin_high = max(0, 1600 - metrics.get("temperature", 1450))
        quality_margin_low = max(0, metrics.get("quality", 0.9) - 0.75)
        
        return {
            "event": "metrics_update",
            "session_id": metrics.get("session_id", ""),
            "sim_time": metrics.get("sim_time", 0.0),
            "metrics": {
                "energy": round(metrics.get("energy", 0), 1),
                "temperature": round(metrics.get("temperature", 0), 1),
                "quality": round(metrics.get("quality", 0), 3),
                "fuel_flow": round(metrics.get("fuel_flow", 0), 1),
                "air_flow": round(metrics.get("air_flow", 0), 1),
                "feed_rate": round(metrics.get("feed_rate", 0), 1)
            },
            "ai": {
                "enabled": status.get("ai_enabled", False),
                "action": metrics.get("last_ai_action"),
                "safety_intervention": metrics.get("safety_intervention")
            },
            "constraint_margins": {
                "temp_high": round(temp_margin_high, 1),
                "quality_low": round(quality_margin_low, 3)
            }
        }
    
    def _create_ai_explanation_event(self, explanation: Dict) -> Dict:
        """Create ai_explanation WebSocket event"""
        return {
            "event": "ai_explanation",
            "time": explanation.get("sim_time", 0.0),
            "action": explanation.get("action_type", "unknown"),
            "reason_top_features": explanation.get("top_features", []),
            "counterfactual": explanation.get("counterfactual", {}),
            "text": explanation.get("explanation_text", "")
        }
    
    def _create_anomaly_alert_event(self, anomaly: Dict) -> Dict:
        """Create anomaly_alert WebSocket event"""
        return {
            "event": "anomaly_alert",
            "type": anomaly.get("type", "unknown"),
            "severity": anomaly.get("severity", 0.0),
            "active": anomaly.get("active", True),
            "timestamp": datetime.now().isoformat()
        }

# Global updater instance
updater = RealtimeUpdater(manager)

@router.websocket("/realtime")
async def websocket_endpoint(
    websocket: WebSocket,
    client_id: str = "default"
):
    """WebSocket endpoint for real-time updates"""
    await manager.connect(websocket, client_id)
    
    # Start updater if this is the first connection
    if manager.connection_count == 1:
        await updater.start()
    
    try:
        # Send initial connection confirmation
        await manager.send_personal_message({
            "event": "connection_established",
            "client_id": client_id,
            "timestamp": datetime.now().isoformat(),
            "update_rate_hz": settings.websocket_update_rate_hz
        }, client_id)
        
        # Keep connection alive and handle incoming messages
        while True:
            try:
                # Wait for messages from client
                data = await websocket.receive_text()
                message = json.loads(data)
                
                # Handle client messages
                await handle_client_message(message, client_id)
                
            except WebSocketDisconnect:
                break
            except json.JSONDecodeError:
                logger.warning(f"Invalid JSON from client {client_id}")
                await manager.send_personal_message({
                    "event": "error",
                    "message": "Invalid JSON format"
                }, client_id)
            except Exception as e:
                logger.error(f"Error handling WebSocket message: {e}")
                break
    
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(client_id)
        
        # Stop updater if no more connections
        if manager.connection_count == 0:
            await updater.stop()

async def handle_client_message(message: Dict[str, Any], client_id: str):
    """Handle incoming messages from WebSocket clients"""
    message_type = message.get("type")
    
    if message_type == "ping":
        # Respond to ping with pong
        await manager.send_personal_message({
            "event": "pong",
            "timestamp": datetime.now().isoformat()
        }, client_id)
    
    elif message_type == "get_status":
        # Send current simulation status
        sim_manager = get_simulation_manager()
        status = await sim_manager.get_status()
        await manager.send_personal_message({
            "event": "status_response",
            "status": status
        }, client_id)
    
    elif message_type == "subscribe":
        # Handle subscription to specific events
        events = message.get("events", [])
        await manager.send_personal_message({
            "event": "subscription_confirmed",
            "subscribed_events": events
        }, client_id)
    
    else:
        logger.warning(f"Unknown message type from {client_id}: {message_type}")

@router.get("/ws-status")
async def get_websocket_status():
    """Get WebSocket connection status"""
    return {
        "active_connections": manager.connection_count,
        "updater_running": updater.is_running,
        "update_rate_hz": settings.websocket_update_rate_hz,
        "connected_clients": list(manager.active_connections.keys())
    }

# Lifecycle management
async def start_websocket_service():
    """Start WebSocket service (called during app startup)"""
    logger.info("WebSocket service ready")

async def stop_websocket_service():
    """Stop WebSocket service (called during app shutdown)"""
    await updater.stop()
    
    # Disconnect all clients
    for client_id in list(manager.active_connections.keys()):
        try:
            websocket = manager.active_connections[client_id]
            await websocket.close()
        except Exception as e:
            logger.error(f"Error closing WebSocket {client_id}: {e}")
        manager.disconnect(client_id)
    
    logger.info("WebSocket service stopped")