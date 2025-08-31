import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from dataclasses import asdict
import json

from app.simulation.kiln_model import KilnSimulator, KilnState, AnomalyType
from app.ml.sac_agent_vertex import cloud_sac_agent, CloudSACAgent, SafetyFilter, SafetyLimits
from app.ml.explainable_ai import get_xai_engine, ExplainableAI, ExplanationResult
from app.models.database import Session, Metric, AIAction, Anomaly
from app.core.database import get_db, get_batch_writer
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

class SimulationManager:
    """Central manager for kiln simulation orchestration"""
    
    def __init__(self):
        self.simulator: Optional[KilnSimulator] = None
        self.rl_agent: Optional[CloudSACAgent] = None
        self.xai_engine: Optional[ExplainableAI] = None
        
        # Session management
        self.current_session_id: Optional[str] = None
        self.session_start_time: Optional[datetime] = None
        self.session_config: Optional[Dict] = None
        
        # Control state
        self.is_running = False
        self.ai_enabled = False
        self.simulation_task: Optional[asyncio.Task] = None
        
        # Performance tracking
        self.last_metrics: Optional[Dict] = None
        self.latest_explanation: Optional[Dict] = None
        self.baseline_energy_buffer = []
        
        # Statistics
        self.step_count = 0
        self.ai_actions_count = 0
        self.safety_interventions_count = 0
        
        # Safety tracking
        self._last_ai_action: Optional[Dict] = None
        self._last_safety_intervention: Optional[str] = None
        
    async def start_simulation(
        self,
        session_id: str,
        config: Optional[Dict] = None,
        seed: Optional[int] = None,
        scenario: str = "baseline"
    ) -> KilnState:
        """Start a new simulation session"""
        
        if self.is_running:
            await self.stop_simulation()
        
        # Initialize components
        self.simulator = KilnSimulator(seed=seed, config=config)
        # Add safety filter to simulator
        self.simulator.safety_filter = SafetyFilter(self.simulator, SafetyLimits())
        
        # Use cloud SAC agent
        self.rl_agent = cloud_sac_agent
        await self.rl_agent.initialize()  # Initialize cloud services
        
        self.xai_engine = get_xai_engine(self.simulator)
        
        # Session setup
        self.current_session_id = session_id
        self.session_start_time = datetime.now()
        self.session_config = config or {}
        
        # Reset state
        self.is_running = True
        self.ai_enabled = False
        self.step_count = 0
        self.ai_actions_count = 0
        self.safety_interventions_count = 0
        self.baseline_energy_buffer.clear()
        
        # Create database session
        async with get_db() as db:
            db_session = Session(
                id=session_id,
                start_time=self.session_start_time,
                seed=seed,
                scenario=scenario,
                model_version="1.0.0",
                notes=f"Config: {json.dumps(config or {})}"
            )
            db.add(db_session)
            await db.commit()
        
        # Start simulation loop
        self.simulation_task = asyncio.create_task(self._simulation_loop())
        
        logger.info(f"Started simulation session {session_id}")
        return self.simulator.state
    
    async def stop_simulation(self) -> Optional[Dict]:
        """Stop current simulation session"""
        
        if not self.is_running:
            return None
        
        self.is_running = False
        self.ai_enabled = False
        
        # Cancel simulation task
        if self.simulation_task:
            self.simulation_task.cancel()
            try:
                await self.simulation_task
            except asyncio.CancelledError:
                pass
        
        # Update database session
        result = {}
        if self.current_session_id:
            async with get_db() as db:
                session = await db.get(Session, self.current_session_id)
                if session:
                    session.end_time = datetime.now()
                    session.baseline_energy = self._calculate_baseline_energy()
                    await db.commit()
            
            duration = (datetime.now() - self.session_start_time).total_seconds()
            result = {
                "session_id": self.current_session_id,
                "duration_s": duration,
                "steps": self.step_count,
                "ai_actions": self.ai_actions_count
            }
        
        # Force flush any pending metrics
        batch_writer = await get_batch_writer()
        await batch_writer.force_flush()
        
        logger.info(f"Stopped simulation session {self.current_session_id}")
        return result
    
    async def reset_simulation(self) -> Optional[Dict]:
        """Reset to new session with same configuration"""
        
        if not self.is_running:
            return None
        
        # Store current config
        config = self.session_config.copy()
        seed = self.simulator.rng.get_state()[1][0] if self.simulator else None
        
        # Stop current simulation
        await self.stop_simulation()
        
        # Generate new session ID
        import uuid
        new_session_id = f"s-{str(uuid.uuid4())[:8]}"
        
        # Start new simulation
        initial_state = await self.start_simulation(
            session_id=new_session_id,
            config=config,
            seed=seed,
            scenario="baseline"
        )
        
        return {
            "session_id": new_session_id,
            "initial_state": {
                "temperature": initial_state.temperature,
                "energy": initial_state.energy,
                "quality": initial_state.quality,
                "fuel_flow": initial_state.fuel_flow,
                "air_flow": initial_state.air_flow,
                "feed_rate": initial_state.feed_rate
            }
        }
    
    async def enable_ai(self) -> Dict[str, Any]:
        """Enable AI control"""
        
        if not self.is_running:
            logger.warning("Cannot enable AI: No active simulation")
            return {"success": False, "error": "No active simulation"}
        
        # Check if agent exists
        if not self.rl_agent:
            logger.warning("Cannot enable AI: RL agent is None")
            return {"success": False, "error": "RL agent not initialized"}
        
        # Check if agent is trained
        if not self.rl_agent.is_initialized or not self.rl_agent.model_ready:
            logger.warning(f"Cannot enable AI: Cloud SAC agent not ready (initialized={self.rl_agent.is_initialized}, model_ready={self.rl_agent.model_ready})")
            return {"success": False, "error": "Cloud SAC agent not ready (Vertex AI service unavailable)"}
        
        self.ai_enabled = True
        logger.info("AI control enabled successfully")
        
        return {
            "success": True,
            "model_version": "Cloud-SAC-Vertex-AI-v1.0",
            "vertex_ai_ready": self.rl_agent.model_ready,
            "timestamp": datetime.now().isoformat()
        }
    
    async def disable_ai(self) -> Dict[str, Any]:
        """Disable AI control"""
        
        self.ai_enabled = False
        logger.info("AI control disabled")
        
        return {
            "reason": "manual_override",
            "timestamp": datetime.now().isoformat()
        }
    
    async def apply_manual_adjustment(
        self,
        fuel_delta_pct: float,
        air_delta_pct: float,
        feed_delta_pct: float,
        reason: str
    ) -> Dict[str, Any]:
        """Apply manual parameter adjustments"""
        
        if not self.simulator:
            return {"success": False, "error": "No active simulation"}
        
        # Store previous values
        prev_values = {
            "fuel_flow": self.simulator.state.fuel_flow,
            "air_flow": self.simulator.state.air_flow,
            "feed_rate": self.simulator.state.feed_rate
        }
        
        # Apply adjustments
        self.simulator.state.fuel_flow *= (1 + fuel_delta_pct / 100.0)
        self.simulator.state.air_flow *= (1 + air_delta_pct / 100.0)
        self.simulator.state.feed_rate *= (1 + feed_delta_pct / 100.0)
        
        # Enforce constraints
        self.simulator._enforce_constraints()
        
        # New values
        new_values = {
            "fuel_flow": self.simulator.state.fuel_flow,
            "air_flow": self.simulator.state.air_flow,
            "feed_rate": self.simulator.state.feed_rate
        }
        
        logger.info(f"Applied manual adjustment: {reason}")
        
        return {
            "success": True,
            "previous_values": prev_values,
            "new_values": new_values,
            "reason": reason
        }
    
    async def inject_anomaly(
        self,
        anomaly_id: str,
        anomaly_type: AnomalyType,
        severity: float,
        duration_s: float
    ) -> Dict[str, Any]:
        """Inject anomaly into simulation"""
        
        if not self.simulator:
            return {"success": False, "error": "No active simulation"}
        
        # Inject into simulator
        injected_id = self.simulator.inject_anomaly(anomaly_type, severity, duration_s)
        
        # Log to database
        async with get_db() as db:
            anomaly_record = Anomaly(
                session_id=self.current_session_id,
                sim_time=self.simulator.state.sim_time,
                type=anomaly_type.value,
                severity=severity,
                duration_s=int(duration_s),
                active=True,
                recovery_actions=json.dumps({})
            )
            db.add(anomaly_record)
            await db.commit()
        
        logger.info(f"Injected anomaly {injected_id}: {anomaly_type.value}")
        
        return {
            "success": True,
            "injected_id": injected_id,
            "timestamp": datetime.now().isoformat()
        }
    
    async def get_status(self) -> Dict[str, Any]:
        """Get current simulation status"""
        
        uptime = 0.0
        if self.session_start_time:
            uptime = (datetime.now() - self.session_start_time).total_seconds()
        
        sim_time = 0.0
        if self.simulator:
            sim_time = self.simulator.state.sim_time
        
        return {
            "running": self.is_running,
            "session_id": self.current_session_id,
            "sim_time": sim_time,
            "uptime": uptime,
            "ai_enabled": self.ai_enabled,
            "speed_multiplier": settings.simulation_speed_multiplier,
            "status": "running" if self.is_running else "stopped",
            "step_count": self.step_count,
            "ai_actions_count": self.ai_actions_count
        }
    
    async def get_current_metrics(self) -> Optional[Dict[str, Any]]:
        """Get current metrics snapshot"""
        
        if not self.simulator or not self.is_running:
            return None
        
        state = self.simulator.state
        
        return {
            "session_id": self.current_session_id,
            "sim_time": state.sim_time,
            "energy": state.energy,
            "temperature": state.temperature,
            "quality": state.quality,
            "fuel_flow": state.fuel_flow,
            "air_flow": state.air_flow,
            "feed_rate": state.feed_rate,
            "timestamp": datetime.now(),
            "last_ai_action": getattr(self, "_last_ai_action", None),
            "safety_intervention": getattr(self, "_last_safety_intervention", None)
        }
    
    async def get_ai_status(self) -> Dict[str, Any]:
        """Get AI control status"""
        
        return {
            "enabled": self.ai_enabled,
            "model_version": "Cloud-SAC-Vertex-AI-v1.0" if self.rl_agent and self.rl_agent.is_initialized else None,
            "vertex_ai_ready": self.rl_agent.model_ready if self.rl_agent else False,
            "last_action": getattr(self, "_last_ai_action", None),
            "safety_interventions": self.safety_interventions_count,
            "uptime_s": (datetime.now() - self.session_start_time).total_seconds() if self.session_start_time else 0
        }
    
    async def get_active_anomalies(self) -> Dict[str, Dict]:
        """Get currently active anomalies"""
        
        if not self.simulator:
            return {}
        
        return self.simulator.get_active_anomalies()
    
    async def get_latest_ai_explanation(self) -> Optional[Dict]:
        """Get latest AI explanation if available"""
        
        return self.latest_explanation
    
    async def _simulation_loop(self):
        """Main simulation loop"""
        
        logger.info("Simulation loop started")
        
        try:
            batch_writer = await get_batch_writer()
            
            while self.is_running:
                # Get current state
                current_state = self.simulator.state
                state_vector = self.simulator.get_state_vector()
                
                # Determine action
                action = None
                safe_action = None
                safety_intervention = None
                
                if self.ai_enabled and self.rl_agent:
                    # Get RL agent's intended action (async cloud prediction)
                    action, ai_info = await self.rl_agent.predict(state_vector, deterministic=True)
                    self.ai_actions_count += 1
                    
                    # --- FIX: EXPLICITLY APPLY SAFETY FILTER ---
                    # The simulator holds the safety filter instance
                    safe_action, intervention = self.simulator.safety_filter.check_action_safety(action)
                    safety_intervention = intervention
                    
                    if safety_intervention:
                        self.safety_interventions_count += 1
                        self._last_safety_intervention = safety_intervention
                        
                    self._last_ai_action = {
                        "fuel": float(safe_action[0]),
                        "air": float(safe_action[1]),
                        "feed": float(safe_action[2])
                    }
                else:
                    # If AI is off, there's no action to take.
                    safe_action = None
                
                # Step simulation WITH THE VALIDATED ACTION
                new_state = self.simulator.step(safe_action, dt=1.0)
                self.step_count += 1
                
                # Generate AI explanation if action was taken
                if action is not None and self.xai_engine:
                    try:
                        explanation = self.xai_engine.explain_action(
                            current_state,
                            state_vector,
                            action,
                            safety_intervention
                        )
                        
                        # Store explanation for WebSocket
                        self.latest_explanation = {
                            "sim_time": new_state.sim_time,
                            "action_type": explanation.action_type,
                            "top_features": explanation.top_features,
                            "counterfactual": explanation.counterfactual,
                            "explanation_text": explanation.explanation_text,
                            "confidence": explanation.confidence_score
                        }
                        
                        # Log to database
                        await self._log_ai_action(explanation, new_state.sim_time)
                        
                    except Exception as e:
                        logger.warning(f"XAI explanation failed: {e}")
                
                # Store metrics
                await self._store_metrics(new_state, action, safety_intervention)
                
                # Update baseline energy buffer (when AI is disabled)
                if not self.ai_enabled:
                    self.baseline_energy_buffer.append(new_state.energy)
                    if len(self.baseline_energy_buffer) > 100:
                        self.baseline_energy_buffer.pop(0)
                
                # Update last metrics for WebSocket
                self.last_metrics = await self.get_current_metrics()
                
                # Sleep for next iteration
                await asyncio.sleep(1.0 / settings.simulation_speed_multiplier)
                
        except asyncio.CancelledError:
            logger.info("Simulation loop cancelled")
        except Exception as e:
            logger.error(f"Simulation loop error: {e}", exc_info=True)
        
        logger.info("Simulation loop ended")
    
    async def _store_metrics(self, state: KilnState, action, safety_intervention):
        """Store metrics to database"""
        
        try:
            metric = Metric(
                session_id=self.current_session_id,
                sim_time=state.sim_time,
                energy_consumption=state.energy,
                temperature=state.temperature,
                clinker_quality=state.quality,
                fuel_flow=state.fuel_flow,
                air_flow=state.air_flow,
                feed_rate=state.feed_rate,
                ai_enabled=self.ai_enabled,
                ai_action_json=json.dumps({
                    "action": action.tolist() if action is not None else None,
                    "safety_intervention": safety_intervention
                }) if action is not None else None
            )
            
            batch_writer = await get_batch_writer()
            await batch_writer.add_metric(metric)
            
        except Exception as e:
            logger.error(f"Failed to store metrics: {e}")
    
    async def _log_ai_action(self, explanation: ExplanationResult, sim_time: float):
        """Log AI action and explanation to database"""
        
        try:
            async with get_db() as db:
                ai_action = AIAction(
                    session_id=self.current_session_id,
                    sim_time=sim_time,
                    action_type=explanation.action_type,
                    action_values=json.dumps(explanation.action_values),
                    explanation=explanation.explanation_text,
                    confidence_score=explanation.confidence_score,
                    counterfactual=json.dumps(explanation.counterfactual),
                    top_features=json.dumps(explanation.top_features)
                )
                db.add(ai_action)
                await db.commit()
                
        except Exception as e:
            logger.error(f"Failed to log AI action: {e}")
    
    def _calculate_baseline_energy(self) -> Optional[float]:
        """Calculate baseline energy consumption"""
        
        if not self.baseline_energy_buffer:
            return None
        
        return sum(self.baseline_energy_buffer) / len(self.baseline_energy_buffer)

# Global simulation manager instance
_sim_manager = None

def get_simulation_manager() -> SimulationManager:
    """Get global simulation manager instance"""
    global _sim_manager
    
    if _sim_manager is None:
        _sim_manager = SimulationManager()
    
    return _sim_manager