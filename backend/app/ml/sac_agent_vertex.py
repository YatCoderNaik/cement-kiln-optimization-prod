"""
Cloud-optimized SAC Agent using Vertex AI for Google Hackathon
Replaces heavy local ML dependencies with Google Cloud services
"""
import numpy as np
import logging
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass
import asyncio

from app.simulation.kiln_model import KilnSimulator, PROCESS_BOUNDS
from app.services.vertex_ai_service import vertex_ai_service

logger = logging.getLogger(__name__)

@dataclass
class SafetyLimits:
    """Safety constraints for the RL agent"""
    temp_min: float = 1320.0  # °C (20°C buffer from hard limit)
    temp_max: float = 1580.0  # °C (20°C buffer from hard limit)
    quality_min: float = 0.80  # Index (5% buffer from hard limit)
    max_action_magnitude: float = 0.15  # Maximum single action
    emergency_stop_temp: float = 1590.0  # °C
    
class SafetyFilter:
    """Safety filter to prevent unsafe actions"""
    
    def __init__(self, simulator: KilnSimulator, limits: SafetyLimits):
        self.simulator = simulator
        self.limits = limits
        
    def check_action_safety(self, action: np.ndarray) -> Tuple[np.ndarray, Optional[str]]:
        """Check and modify action for safety, return (safe_action, intervention_reason)"""
        safe_action = action.copy()
        intervention = None
        
        # 1. Magnitude limiting
        if np.max(np.abs(action)) > self.limits.max_action_magnitude:
            safe_action = np.clip(action, -self.limits.max_action_magnitude, 
                                self.limits.max_action_magnitude)
            intervention = "action_magnitude_limited"
        
        # 2. Temperature prediction check
        predicted_temp = self.simulator.predict_temperature_change(safe_action)
        
        if predicted_temp > self.limits.temp_max:
            # Reduce fuel, increase air to cool down
            safe_action[0] = min(safe_action[0], -0.05)  # Reduce fuel by at least 5%
            safe_action[1] = max(safe_action[1], 0.05)   # Increase air by at least 5%
            intervention = "temperature_protection_high"
            
        elif predicted_temp < self.limits.temp_min:
            # Increase fuel, reduce air to heat up
            safe_action[0] = max(safe_action[0], 0.02)   # Increase fuel by at least 2%
            safe_action[1] = min(safe_action[1], -0.02)  # Reduce air by at least 2%
            intervention = "temperature_protection_low"
        
        # 3. Emergency stop check
        current_temp = self.simulator.state.temperature
        if current_temp > self.limits.emergency_stop_temp:
            # Emergency cooling action
            safe_action = np.array([-0.15, 0.15, -0.05])  # Max fuel reduction, max air increase
            intervention = "emergency_temperature_stop"
        
        # 4. Quality prediction (simplified)
        current_quality = self.simulator.state.quality
        if current_quality < self.limits.quality_min:
            # Conservative actions only
            safe_action = safe_action * 0.5
            intervention = "quality_protection"
        
        return safe_action, intervention

class CloudSACAgent:
    """
    Cloud-native SAC Agent using Google Vertex AI
    Showcases cloud-first architecture for hackathon
    """
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.safety_limits = SafetyLimits()
        self.is_initialized = False
        self.model_ready = False
        
        # Action bounds
        self.action_bounds = {
            "low": np.array([-0.15, -0.20, -0.08]),
            "high": np.array([0.15, 0.20, 0.08])
        }
        
        # State normalization parameters (would be loaded from Cloud Storage)
        self.obs_mean = np.zeros(19)
        self.obs_std = np.ones(19)
        
    async def initialize(self):
        """Initialize cloud services"""
        try:
            logger.info("Initializing Cloud SAC Agent...")
            
            # Initialize Vertex AI service
            await vertex_ai_service.initialize()
            
            # Load normalization parameters from Cloud Storage (mock for demo)
            await self._load_normalization_params()
            
            self.is_initialized = vertex_ai_service.is_initialized
            self.model_ready = vertex_ai_service.model_ready
            
            logger.info(f"Cloud SAC Agent initialized. Model ready: {self.model_ready}")
            
        except Exception as e:
            logger.error(f"Failed to initialize Cloud SAC Agent: {e}")
            self.is_initialized = False
            self.model_ready = False
    
    async def _load_normalization_params(self):
        """Load observation normalization parameters from Cloud Storage"""
        # In production, this would load from Google Cloud Storage
        # For demo, using default normalization
        logger.info("Loading normalization parameters from Cloud Storage...")
        
        # Mock normalization parameters (would come from Cloud Storage)
        self.obs_mean = np.array([
            1500.0, 1480.0, 1450.0,  # Temperatures
            0.21, 0.08, 0.03,        # Gas compositions
            2.1, 1.8,                # Pressures  
            50.0, 48.0, 45.0,        # Flow rates
            0.92,                    # Quality
            180.0,                   # Energy
            1.0, 0.0, 0.0,          # Anomaly flags
            100.0, 90.0, 80.0       # Additional features
        ])
        
        self.obs_std = np.array([
            50.0, 50.0, 50.0,       # Temperature std
            0.05, 0.02, 0.01,       # Gas std
            0.3, 0.3,               # Pressure std
            10.0, 10.0, 10.0,       # Flow std
            0.05,                   # Quality std
            20.0,                   # Energy std
            0.5, 0.5, 0.5,          # Anomaly std
            20.0, 20.0, 20.0        # Additional std
        ])
    
    def normalize_observation(self, obs: np.ndarray) -> np.ndarray:
        """Normalize observation using cloud-loaded parameters"""
        return (obs - self.obs_mean) / (self.obs_std + 1e-8)
    
    async def predict(self, observation: np.ndarray, deterministic: bool = False) -> Tuple[np.ndarray, Dict[str, Any]]:
        """
        Predict action using Vertex AI
        Replaces stable_baselines3.SAC.predict()
        """
        if not self.is_initialized:
            await self.initialize()
        
        # Normalize observation
        norm_obs = self.normalize_observation(observation)
        
        # Get prediction from Vertex AI
        prediction_result = await vertex_ai_service.predict_action(norm_obs)
        
        # Extract action and ensure bounds
        raw_action = prediction_result["action"]
        action = np.clip(raw_action, self.action_bounds["low"], self.action_bounds["high"])
        
        # Add deterministic behavior if requested
        if deterministic and prediction_result["source"] != "vertex_ai":
            # For rule-based fallback, make it more deterministic
            action = action * 0.8  # Reduce action magnitude for stability
        
        # Prediction info
        prediction_info = {
            "source": prediction_result["source"],
            "confidence": prediction_result["confidence"],
            "model_version": prediction_result["model_version"],
            "vertex_ai_available": self.model_ready,
            "action_clipped": not np.allclose(raw_action, action)
        }
        
        return action, prediction_info
    
    async def get_explainable_ai(self, observation: np.ndarray, action: np.ndarray) -> Dict[str, Any]:
        """
        Get explainable AI insights using Vertex AI XAI
        Showcases Google Cloud's explainability features
        """
        norm_obs = self.normalize_observation(observation)
        return await vertex_ai_service.get_explainable_ai(norm_obs, action)
    
    def get_status(self) -> Dict[str, Any]:
        """Get agent status for health monitoring"""
        vertex_status = vertex_ai_service.get_status()
        
        return {
            "agent_type": "cloud_sac_vertex_ai",
            "initialized": self.is_initialized,
            "model_ready": self.model_ready,
            "vertex_ai_service": vertex_status,
            "safety_limits": {
                "temp_range": [self.safety_limits.temp_min, self.safety_limits.temp_max],
                "quality_min": self.safety_limits.quality_min,
                "max_action": self.safety_limits.max_action_magnitude
            },
            "action_bounds": {
                "low": self.action_bounds["low"].tolist(),
                "high": self.action_bounds["high"].tolist()
            }
        }

# Global instance for the application
cloud_sac_agent = CloudSACAgent()