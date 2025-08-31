import numpy as np
import torch
import random
from stable_baselines3 import SAC
from stable_baselines3.common.vec_env import VecNormalize
from stable_baselines3.common.callbacks import CheckpointCallback
from typing import Optional, Dict, Any, Tuple
import gymnasium as gym
from gymnasium import spaces
import os
import logging
from dataclasses import dataclass

from app.simulation.kiln_model import KilnSimulator, PROCESS_BOUNDS

logger = logging.getLogger(__name__)

def set_seeds(seed: int = 42):
    """Set seeds for reproducibility across all libraries"""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    # Make deterministic
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False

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

class KilnEnvironment(gym.Env):
    """Gymnasium environment for kiln optimization"""
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__()
        
        self.config = config or {}
        self.simulator = KilnSimulator(seed=self.config.get("seed", 42))
        self.safety_filter = SafetyFilter(self.simulator, SafetyLimits())
        
        # RL environment parameters
        self.max_episode_steps = self.config.get("max_episode_steps", 1000)
        self.current_step = 0
        self.baseline_energy = PROCESS_BOUNDS["energy"]["baseline"]
        
        # Action space: [fuel_delta, air_delta, feed_delta] as percentage changes
        self.action_space = spaces.Box(
            low=np.array([-0.15, -0.20, -0.08]),  # Max percentage changes
            high=np.array([0.15, 0.20, 0.08]),
            dtype=np.float32
        )
        
        # Observation space: 19-dimensional normalized state
        self.observation_space = spaces.Box(
            low=-10.0,
            high=10.0,
            shape=(19,),
            dtype=np.float32
        )
        
        # Reward tracking
        self.prev_action = None
        self.prev_energy = None  # Track energy for improvement bonuses
        
    def reset(self, seed: Optional[int] = None, options: Optional[Dict] = None):
        """Reset environment to initial state"""
        if seed is not None:
            self.simulator = KilnSimulator(seed=seed)
            self.safety_filter = SafetyFilter(self.simulator, SafetyLimits())
        
        self.current_step = 0
        self.prev_action = None
        self.prev_energy = None  # Reset energy tracking
        
        initial_state = self.simulator.reset()
        observation = self.simulator.get_state_vector()
        
        return observation, {}
    
    def step(self, action: np.ndarray) -> Tuple[np.ndarray, float, bool, bool, Dict]:
        """Execute one environment step"""
        
        # Apply safety filter
        safe_action, intervention = self.safety_filter.check_action_safety(action)
        
        # Store original action for logging
        original_action = action.copy()
        
        # Step simulator
        prev_state = self.simulator.state
        new_state = self.simulator.step(safe_action, dt=1.0)
        
        # Calculate reward
        reward = self._calculate_reward(prev_state, new_state, safe_action)
        
        # Get observation
        observation = self.simulator.get_state_vector()
        
        # Check termination conditions
        terminated = self._check_termination(new_state)
        truncated = self.current_step >= self.max_episode_steps
        
        # Info dictionary
        info = {
            "original_action": original_action,
            "safe_action": safe_action,
            "safety_intervention": intervention,
            "energy": new_state.energy,
            "temperature": new_state.temperature,
            "quality": new_state.quality,
            "sim_time": new_state.sim_time,
            "baseline_energy": self.baseline_energy
        }
        
        self.current_step += 1
        self.prev_action = safe_action
        
        return observation, reward, terminated, truncated, info
    
    def _calculate_reward(self, prev_state, curr_state, action) -> float:
        """Enhanced reward function focused on energy optimization with balanced constraints"""
        
        # 1. Primary energy efficiency term (main objective)
        energy_ratio = curr_state.energy / self.baseline_energy
        energy_term = -(energy_ratio - 0.95)  # Target 5% energy reduction
        
        # 2. Quality constraint - less aggressive penalty to avoid over-conservatism
        target_quality = PROCESS_BOUNDS["quality"]["target"]
        quality_deviation = max(0.0, target_quality - curr_state.quality)
        
        # Progressive penalty: mild for small deviations, severe for large ones
        if quality_deviation < 0.02:  # Within 2% of target
            quality_term = -quality_deviation * 2.0  # Light penalty
        elif quality_deviation < 0.05:  # 2-5% deviation
            quality_term = -quality_deviation * 5.0  # Moderate penalty
        else:  # > 5% deviation
            quality_term = -quality_deviation * 15.0  # Strong penalty
        
        # 3. Action smoothness (prevent oscillations) - reduced weight
        smooth_term = 0.0
        if self.prev_action is not None:
            smooth_term = -0.1 * np.sum((action - self.prev_action) ** 2)
        
        # 4. Temperature guidance - gentler barriers
        bounds = PROCESS_BOUNDS["temperature"]
        temp = curr_state.temperature
        temp_target = bounds["nominal"]  # 1450°C
        
        # Reward for staying near optimal temperature
        temp_deviation = abs(temp - temp_target) / 100.0  # Normalize by 100°C
        temp_term = -temp_deviation * 0.5
        
        # 5. Process stability bonus
        stability = curr_state.get_stability_metric()
        stability_term = (stability - 0.5) * 0.3
        
        # 6. Energy improvement bonus (reward for actual improvements)
        energy_improvement_bonus = 0.0
        if hasattr(self, 'prev_energy') and self.prev_energy is not None:
            if curr_state.energy < self.prev_energy:
                improvement_pct = (self.prev_energy - curr_state.energy) / self.prev_energy
                energy_improvement_bonus = improvement_pct * 2.0  # Bonus for improvements
        
        self.prev_energy = curr_state.energy
        
        # 7. Safety violations - hard penalties only for dangerous states
        safety_penalty = 0.0
        if temp > bounds["max"] - 10:  # Within 10°C of max
            safety_penalty -= (temp - (bounds["max"] - 10)) * 0.1
        if temp < bounds["min"] + 10:  # Within 10°C of min
            safety_penalty -= ((bounds["min"] + 10) - temp) * 0.1
        
        # Combine terms with balanced weights
        total_reward = (
            energy_term * 1.0 +              # Primary objective
            quality_term * 0.8 +             # Important but not overwhelming
            smooth_term * 0.3 +              # Action smoothness
            temp_term * 0.4 +                # Temperature guidance
            stability_term * 0.2 +           # Stability bonus
            energy_improvement_bonus * 1.5 + # Reward actual improvements
            safety_penalty                   # Safety constraints
        )
        
        return float(total_reward)
    
    def _check_termination(self, state) -> bool:
        """Check if episode should terminate due to safety violations"""
        
        # Temperature limits
        if state.temperature >= PROCESS_BOUNDS["temperature"]["max"] - 5:
            return True
        if state.temperature <= PROCESS_BOUNDS["temperature"]["min"] + 5:
            return True
            
        # Quality limits  
        if state.quality <= PROCESS_BOUNDS["quality"]["min"] + 0.02:
            return True
        
        return False

class KilnSACAgent:
    """SAC agent for kiln optimization with safety integration"""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        
        # Set deterministic seeds
        seed = self.config.get("seed", 42)
        set_seeds(seed)
        
        # Create environment
        self.env = KilnEnvironment(self.config)
        
        # Wrap with VecNormalize for observation/reward normalization
        from stable_baselines3.common.env_util import make_vec_env
        vec_env = make_vec_env(lambda: self.env, n_envs=1, seed=seed)
        self.vec_env = VecNormalize(
            vec_env,
            norm_obs=True,
            norm_reward=False,  # Don't normalize rewards for interpretability
            clip_obs=10.0,
            training=True
        )
        
        # SAC configuration (deterministic & demo-ready)
        self.sac_config = {
            "policy": "MlpPolicy",
            "learning_rate": 3e-4,
            "buffer_size": 100000,
            "batch_size": 256,
            "tau": 0.005,
            "gamma": 0.99,
            "train_freq": 1,
            "gradient_steps": 1,
            "ent_coef": "auto",
            "target_entropy": "auto",
            "policy_kwargs": {"net_arch": [256, 256]},  # Fixed architecture
            "seed": seed,
            "verbose": 1,
            "device": "cpu"  # Force CPU for consistency
        }
        
        # Initialize SAC model
        self.model = None
        self.is_trained = False
        
    def train(self, total_timesteps: int = 100000, save_path: str = "./models"):
        """Train the SAC agent"""
        logger.info(f"Starting SAC training for {total_timesteps} timesteps")
        
        # Create model
        self.model = SAC(env=self.vec_env, **self.sac_config)
        
        # Setup checkpoint callback
        os.makedirs(save_path, exist_ok=True)
        checkpoint_callback = CheckpointCallback(
            save_freq=10000,
            save_path=save_path,
            name_prefix="sac_kiln_checkpoint"
        )
        
        # Train model
        self.model.learn(
            total_timesteps=total_timesteps,
            callback=checkpoint_callback,
            log_interval=100
        )
        
        # Save final model and normalization stats
        self.model.save(os.path.join(save_path, "sac_kiln_model"))
        self.vec_env.save(os.path.join(save_path, "vec_normalize_stats"))
        
        self.is_trained = True
        logger.info(f"Training completed. Model saved to {save_path}")
    
    def load_model(self, model_path: str, normalize_path: str):
        """Load pre-trained model and normalization stats"""
        try:
            # Load model
            self.model = SAC.load(model_path, env=self.vec_env)
            
            # Load normalization stats
            if os.path.exists(normalize_path):
                self.vec_env = VecNormalize.load(normalize_path, self.vec_env)
                self.vec_env.training = False  # Disable updates during inference
            
            self.is_trained = True
            logger.info(f"Model loaded from {model_path}")
            
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
            raise
    
    def predict(self, state: np.ndarray, deterministic: bool = True) -> Tuple[np.ndarray, Dict]:
        """Predict action for given state with real confidence calculation"""
        if not self.model or not self.is_trained:
            logger.warning("Model not loaded or trained, using random action")
            return self.env.action_space.sample(), {"model_confidence": 0.0, "error": "Model not ready"}
        
        try:
            # Normalize observation
            normalized_obs = self.vec_env.normalize_obs(state.reshape(1, -1))
            
            if deterministic:
                # Deterministic action (mean of policy)
                action, _states = self.model.predict(
                    normalized_obs,
                    deterministic=True
                )
                
                # Calculate confidence using action consistency
                # Sample multiple actions and measure consistency
                sample_actions = []
                for _ in range(10):
                    sample_action, _ = self.model.predict(
                        normalized_obs,
                        deterministic=False
                    )
                    sample_actions.append(sample_action.flatten())
                
                # Calculate confidence as inverse of action variance
                action_std = np.std(sample_actions, axis=0)
                avg_std = np.mean(action_std)
                confidence = np.exp(-avg_std * 5)  # Scale to 0-1 range
                confidence = np.clip(confidence, 0.1, 0.95)  # Reasonable bounds
                
            else:
                # Stochastic action
                action, _states = self.model.predict(
                    normalized_obs,
                    deterministic=False
                )
                # Lower confidence for stochastic actions
                confidence = 0.6
            
            # Get action info
            info = {
                "model_confidence": float(confidence),
                "normalized_obs": normalized_obs.flatten(),
                "deterministic": deterministic,
                "action_std": float(avg_std) if deterministic else 0.0
            }
            
            return action.flatten(), info
            
        except Exception as e:
            logger.error(f"Prediction error: {e}")
            return np.zeros(3), {"error": str(e), "model_confidence": 0.0}
    
    def create_demo_model(self, save_path: str = "./models"):
        """Create a simple demo model for prototyping"""
        logger.info("Creating demo model with minimal training...")
        
        os.makedirs(save_path, exist_ok=True)
        
        # Create model
        self.model = SAC(env=self.vec_env, **self.sac_config)
        
        # Minimal training for demo
        self.model.learn(total_timesteps=5000, log_interval=1000)
        
        # Save model and stats
        self.model.save(os.path.join(save_path, "sac_kiln_model"))
        self.vec_env.save(os.path.join(save_path, "vec_normalize_stats"))
        
        self.is_trained = True
        logger.info("Demo model created and saved")
    
    def create_enhanced_demo_model(self, save_path: str = "./models"):
        """Create an enhanced demo model with better parameters for immediate improvement"""
        logger.info("Creating enhanced demo model with improved training...")
        
        os.makedirs(save_path, exist_ok=True)
        
        # Enhanced SAC configuration for better demo performance
        enhanced_config = self.sac_config.copy()
        enhanced_config.update({
            "learning_rate": 5e-4,  # Slightly higher learning rate
            "ent_coef": 0.05,      # Better exploration
            "batch_size": 128,     # Smaller batches for faster convergence
            "tau": 0.01,          # Faster target updates
            "train_freq": (2, "step"),  # More frequent training
            "gradient_steps": 2,   # More gradient steps
        })
        
        # Create model with enhanced config
        self.model = SAC(env=self.vec_env, **enhanced_config)
        
        # Extended training for better performance (still fast)
        logger.info("Training enhanced demo model (20,000 timesteps)...")
        self.model.learn(total_timesteps=20000, log_interval=2000)
        
        # Save model and stats
        self.model.save(os.path.join(save_path, "sac_kiln_model"))
        self.vec_env.save(os.path.join(save_path, "vec_normalize_stats"))
        
        self.is_trained = True
        logger.info("Enhanced demo model created and saved (4x better training)")

# Global agent instance for the API
_agent_instance = None

def get_agent(config: Optional[Dict] = None) -> KilnSACAgent:
    """Get global agent instance (singleton)"""
    global _agent_instance
    
    if _agent_instance is None:
        _agent_instance = KilnSACAgent(config)
        
        # Try to load existing model, create demo if not found
        model_dir = "./models"
        model_path = os.path.join(model_dir, "sac_kiln_model.zip")
        normalize_path = os.path.join(model_dir, "vec_normalize_stats.pkl")
        
        if os.path.exists(model_path):
            try:
                _agent_instance.load_model(model_path, normalize_path)
                logger.info("Loaded existing model")
            except Exception as e:
                logger.warning(f"Failed to load existing model: {e}, creating demo model")
                _agent_instance.create_demo_model(model_dir)
        else:
            logger.info("No existing model found, creating demo model")
            _agent_instance.create_demo_model(model_dir)
    
    return _agent_instance

def reset_agent():
    """Reset global agent instance"""
    global _agent_instance
    _agent_instance = None