import numpy as np
from typing import Dict, Optional, Tuple, Any
from dataclasses import dataclass
import json
import logging
from enum import Enum

logger = logging.getLogger(__name__)

# Process variable bounds and units
PROCESS_BOUNDS = {
    "temperature": {"min": 1300, "max": 1600, "unit": "°C", "nominal": 1450},
    "fuel_flow": {"min": 20, "max": 40, "unit": "t/h", "nominal": 30},
    "air_flow": {"min": 80, "max": 160, "unit": "Nm³/min", "nominal": 120},
    "feed_rate": {"min": 180, "max": 250, "unit": "t/h", "nominal": 220},
    "energy": {"min": 80, "max": 150, "unit": "kWh/ton", "baseline": 120},
    "quality": {"min": 0.75, "max": 1.0, "unit": "index", "target": 0.90}
}

# Physical constants
FUEL_HEATING_VALUE = 25.0      # MJ/kg
THERMAL_MASS = 500.0           # MJ/°C
HEAT_LOSS_COEFF = 0.02         # per °C above ambient
AMBIENT_TEMP = 25.0            # °C
FUEL_ENERGY_DENSITY = 7.0      # kWh/kg
FAN_POWER_COEFF = 0.5          # kW per Nm³/min
FEED_MOTOR_POWER = 200         # kW

# Rate limiting (per minute) - Increased for better responsiveness
MAX_RATE_LIMITS = {
    "fuel": 0.15,   # 15% per minute (was 5%) - more responsive
    "air": 0.20,    # 20% per minute (was 8%) - more responsive  
    "feed": 0.10    # 10% per minute (was 3%) - more responsive
}

class AnomalyType(Enum):
    FUEL_QUALITY_DROP = "fuel_quality_drop"
    AIR_RESTRICTION = "air_restriction"
    FEED_BLOCKAGE = "feed_blockage"

@dataclass
class KilnState:
    """Kiln process state with explicit units"""
    # Process variables
    temperature: float      # °C
    fuel_flow: float       # t/h
    air_flow: float        # Nm³/min
    feed_rate: float       # t/h
    
    # Derived metrics
    energy: float          # kWh/ton
    quality: float         # index 0-1
    
    # Timestamps
    sim_time: float        # seconds
    
    # Control history for trend analysis
    temperature_history: list = None
    control_history: list = None
    
    def __post_init__(self):
        if self.temperature_history is None:
            self.temperature_history = []
        if self.control_history is None:
            self.control_history = []
    
    def get_temperature_trend(self, window=5) -> float:
        """Calculate temperature trend (°C/min)"""
        if len(self.temperature_history) < 2:
            return 0.0
        
        recent = self.temperature_history[-window:]
        if len(recent) < 2:
            return 0.0
            
        # Linear trend over last window
        x = np.arange(len(recent))
        y = np.array(recent)
        trend = np.polyfit(x, y, 1)[0] * 60  # Convert to per minute
        return float(trend)
    
    def get_stability_metric(self) -> float:
        """Calculate process stability (0-1, higher is more stable)"""
        if len(self.temperature_history) < 10:
            return 0.5
        
        recent_temps = np.array(self.temperature_history[-10:])
        stability = 1.0 - min(1.0, np.std(recent_temps) / 50.0)
        return float(stability)

@dataclass
class Anomaly:
    """Active anomaly affecting the process"""
    type: AnomalyType
    severity: float        # 0.1 to 1.0
    start_time: float     # sim_time when started
    duration_s: float     # planned duration
    active: bool = True
    
    def is_expired(self, current_time: float) -> bool:
        """Check if anomaly has expired"""
        return current_time >= (self.start_time + self.duration_s)

class KilnSimulator:
    """Physics-based kiln simulation with anomaly injection"""
    
    def __init__(self, seed: Optional[int] = None, config: Optional[Dict] = None):
        """Initialize simulator with optional configuration"""
        self.rng = np.random.RandomState(seed) if seed else np.random.RandomState()
        self.config = config or {}
        
        # Initialize state to nominal values
        self.state = KilnState(
            temperature=PROCESS_BOUNDS["temperature"]["nominal"],
            fuel_flow=PROCESS_BOUNDS["fuel_flow"]["nominal"], 
            air_flow=PROCESS_BOUNDS["air_flow"]["nominal"],
            feed_rate=PROCESS_BOUNDS["feed_rate"]["nominal"],
            energy=PROCESS_BOUNDS["energy"]["baseline"],
            quality=PROCESS_BOUNDS["quality"]["target"],
            sim_time=0.0
        )
        
        # Active anomalies
        self.anomalies: Dict[str, Anomaly] = {}
        
        # Control constraints
        self.previous_control = [0.0, 0.0, 0.0]  # Previous control action
        self.last_update_time = 0.0
        
    def step(self, control_action: Optional[np.ndarray] = None, dt: float = 1.0) -> KilnState:
        """Step simulation forward by dt seconds"""
        
        # Apply rate limiting to control action
        if control_action is not None:
            control_action = self._apply_rate_limits(control_action, dt)
            
            # Apply control action
            self.state.fuel_flow *= (1 + control_action[0])
            self.state.air_flow *= (1 + control_action[1]) 
            self.state.feed_rate *= (1 + control_action[2])
            
            # Store control history
            self.state.control_history.append(control_action.tolist())
            if len(self.state.control_history) > 10:
                self.state.control_history.pop(0)
        
        # Apply anomaly effects
        self._apply_anomaly_effects()
        
        # Update physics
        self.state.temperature = self._calculate_temperature(dt)
        self.state.energy = self._calculate_energy_consumption()
        self.state.quality = self._calculate_quality()
        
        # Add process noise
        self._add_process_noise()
        
        # Enforce hard constraints
        self._enforce_constraints()
        
        # Update time and history
        self.state.sim_time += dt
        self.state.temperature_history.append(self.state.temperature)
        if len(self.state.temperature_history) > 100:
            self.state.temperature_history.pop(0)
        
        # Clean up expired anomalies
        self._cleanup_anomalies()
        
        return self.state
    
    def _calculate_temperature(self, dt: float) -> float:
        """Heat balance with explicit units"""
        current_temp = self.state.temperature
        fuel_flow = self.state.fuel_flow
        air_flow = self.state.air_flow
        feed_rate = self.state.feed_rate
        
        # --- FIX: Calculate effective heating value based on anomalies ---
        effective_heating_value = FUEL_HEATING_VALUE
        for anomaly in self.anomalies.values():
            if anomaly.active and anomaly.type == AnomalyType.FUEL_QUALITY_DROP:
                # Reduce heating value by a factor of severity
                effective_heating_value *= (1.0 - anomaly.severity * 0.25)
        
        # Heat input from fuel (MW)
        # Use the new effective_heating_value
        heat_input = fuel_flow * 1000 * effective_heating_value / 3600
        
        # Heat loss to environment (MW)
        heat_loss = HEAT_LOSS_COEFF * (current_temp - AMBIENT_TEMP)
        
        # Heat demand for material heating (MW) - improved sensitivity
        heat_demand = feed_rate * 1000 * 1.5 / 3600  # Increased from 1.2 to 1.5 for better sensitivity
        
        # Air flow cooling effect (improved sensitivity)
        air_cooling = (air_flow - PROCESS_BOUNDS["air_flow"]["nominal"]) * 0.05  # Increased from 0.01 to 0.05
        
        # Net temperature change
        net_heat = heat_input - heat_loss - heat_demand - air_cooling
        temp_change = net_heat * 3600 / THERMAL_MASS
        
        new_temp = current_temp + temp_change * dt
        
        return np.clip(new_temp, 
                      PROCESS_BOUNDS["temperature"]["min"], 
                      PROCESS_BOUNDS["temperature"]["max"])
    
    def _calculate_energy_consumption(self) -> float:
        """Energy consumption in kWh/ton clinker"""
        fuel_flow = self.state.fuel_flow
        air_flow = self.state.air_flow
        feed_rate = self.state.feed_rate
        
        # Fuel energy (kWh/h)
        fuel_energy = fuel_flow * 1000 * FUEL_ENERGY_DENSITY
        
        # Fan energy (kWh/h)
        fan_energy = air_flow * FAN_POWER_COEFF
        
        # Feed motor energy (proportional to feed rate for realistic impact)
        feed_energy = FEED_MOTOR_POWER * (feed_rate / PROCESS_BOUNDS["feed_rate"]["nominal"])
        
        # Total energy per hour
        total_energy = fuel_energy + fan_energy + feed_energy
        
        # Energy per ton of clinker
        energy_per_ton = total_energy / feed_rate if feed_rate > 0 else 999
        
        return np.clip(energy_per_ton,
                      PROCESS_BOUNDS["energy"]["min"],
                      PROCESS_BOUNDS["energy"]["max"])
    
    def _calculate_quality(self) -> float:
        """Calculate clinker quality based on temperature profile"""
        temp = self.state.temperature
        target_temp = PROCESS_BOUNDS["temperature"]["nominal"]
        
        # Quality peaks around target temperature
        temp_deviation = abs(temp - target_temp) / 100.0
        base_quality = 0.95 - temp_deviation * 0.5
        
        # Stability bonus
        stability = self.state.get_stability_metric()
        quality_bonus = (stability - 0.5) * 0.1
        
        final_quality = base_quality + quality_bonus
        
        return np.clip(final_quality,
                      PROCESS_BOUNDS["quality"]["min"],
                      PROCESS_BOUNDS["quality"]["max"])
    
    def _apply_rate_limits(self, action: np.ndarray, dt: float) -> np.ndarray:
        """Apply rate limiting constraints"""
        max_changes = np.array([
            MAX_RATE_LIMITS["fuel"] * dt / 60.0,  # Scale by dt
            MAX_RATE_LIMITS["air"] * dt / 60.0,
            MAX_RATE_LIMITS["feed"] * dt / 60.0
        ])
        
        # Clip action to rate limits
        limited_action = np.clip(action, -max_changes, max_changes)
        
        # Also limit based on previous action (smoothing)
        if hasattr(self, 'previous_control'):
            action_delta = limited_action - np.array(self.previous_control)
            max_delta = max_changes * 0.5  # Additional smoothing
            action_delta = np.clip(action_delta, -max_delta, max_delta)
            limited_action = np.array(self.previous_control) + action_delta
        
        self.previous_control = limited_action.tolist()
        return limited_action
    
    def _add_process_noise(self):
        """Add realistic process noise (reduced for better control visibility)"""
        # Temperature noise (±0.5°C, was ±2°C)
        self.state.temperature += self.rng.normal(0, 0.5)
        
        # Energy noise (±0.3 kWh/ton, was ±1.0)
        self.state.energy += self.rng.normal(0, 0.3)
        
        # Quality noise (±0.005, was ±0.01)
        self.state.quality += self.rng.normal(0, 0.005)
    
    def _enforce_constraints(self):
        """Enforce hard process constraints"""
        bounds = PROCESS_BOUNDS
        
        self.state.temperature = np.clip(self.state.temperature,
                                       bounds["temperature"]["min"],
                                       bounds["temperature"]["max"])
        
        self.state.fuel_flow = np.clip(self.state.fuel_flow,
                                     bounds["fuel_flow"]["min"],
                                     bounds["fuel_flow"]["max"])
        
        self.state.air_flow = np.clip(self.state.air_flow,
                                    bounds["air_flow"]["min"],
                                    bounds["air_flow"]["max"])
        
        self.state.feed_rate = np.clip(self.state.feed_rate,
                                     bounds["feed_rate"]["min"],
                                     bounds["feed_rate"]["max"])
        
        self.state.energy = np.clip(self.state.energy,
                                  bounds["energy"]["min"],
                                  bounds["energy"]["max"])
        
        self.state.quality = np.clip(self.state.quality,
                                   bounds["quality"]["min"],
                                   bounds["quality"]["max"])
    
    def inject_anomaly(self, anomaly_type: AnomalyType, severity: float, duration_s: float) -> str:
        """Inject an anomaly into the process"""
        anomaly_id = f"{anomaly_type.value}_{int(self.state.sim_time)}_{self.rng.randint(1000)}"
        
        anomaly = Anomaly(
            type=anomaly_type,
            severity=severity,
            start_time=self.state.sim_time,
            duration_s=duration_s
        )
        
        self.anomalies[anomaly_id] = anomaly
        logger.info(f"Injected anomaly {anomaly_id}: {anomaly_type.value} severity={severity}")
        
        return anomaly_id
    
    def _apply_anomaly_effects(self):
        """Apply effects of active anomalies"""
        for anomaly in self.anomalies.values():
            if not anomaly.active:
                continue
                
            severity = anomaly.severity
            
            if anomaly.type == AnomalyType.FUEL_QUALITY_DROP:
                # Fuel quality drop affects heating value, not flow rate directly
                # The effect is handled in _calculate_temperature method
                pass
                
            elif anomaly.type == AnomalyType.AIR_RESTRICTION:
                # Reduced air flow capability
                max_air = PROCESS_BOUNDS["air_flow"]["max"]
                self.state.air_flow = min(self.state.air_flow, max_air * (1 - severity * 0.5))
                
            elif anomaly.type == AnomalyType.FEED_BLOCKAGE:
                # Reduced feed rate
                self.state.feed_rate *= (1 - severity * 0.2)
    
    def _cleanup_anomalies(self):
        """Remove expired anomalies"""
        expired = [aid for aid, anomaly in self.anomalies.items() 
                  if anomaly.is_expired(self.state.sim_time)]
        
        for aid in expired:
            logger.info(f"Anomaly {aid} expired")
            del self.anomalies[aid]
    
    def get_active_anomalies(self) -> Dict[str, Dict]:
        """Get currently active anomalies"""
        return {
            aid: {
                "type": anomaly.type.value,
                "severity": anomaly.severity,
                "start_time": anomaly.start_time,
                "duration_s": anomaly.duration_s,
                "active": anomaly.active
            }
            for aid, anomaly in self.anomalies.items()
            if anomaly.active
        }
    
    def get_state_vector(self) -> np.ndarray:
        """Get normalized state vector for RL agent (19D)"""
        bounds = PROCESS_BOUNDS
        
        # Normalize process variables (0-1)
        temp_norm = (self.state.temperature - bounds["temperature"]["min"]) / \
                   (bounds["temperature"]["max"] - bounds["temperature"]["min"])
        
        energy_norm = (self.state.energy - bounds["energy"]["min"]) / \
                     (bounds["energy"]["max"] - bounds["energy"]["min"])
        
        quality_norm = (self.state.quality - bounds["quality"]["min"]) / \
                      (bounds["quality"]["max"] - bounds["quality"]["min"])
        
        fuel_norm = (self.state.fuel_flow - bounds["fuel_flow"]["min"]) / \
                   (bounds["fuel_flow"]["max"] - bounds["fuel_flow"]["min"])
        
        air_norm = (self.state.air_flow - bounds["air_flow"]["min"]) / \
                  (bounds["air_flow"]["max"] - bounds["air_flow"]["min"])
        
        feed_norm = (self.state.feed_rate - bounds["feed_rate"]["min"]) / \
                   (bounds["feed_rate"]["max"] - bounds["feed_rate"]["min"])
        
        # Temperature trend
        temp_trend = self.state.get_temperature_trend() / 10.0
        
        # Last 3 control actions (6D)
        control_history = self.state.control_history[-3:] if self.state.control_history else []
        while len(control_history) < 3:
            control_history.insert(0, [0.0, 0.0, 0.0])
        
        control_flat = [item for sublist in control_history for item in sublist]
        
        # Stability metric
        stability = self.state.get_stability_metric()
        
        # Constraint margins
        temp_margin_high = (bounds["temperature"]["max"] - self.state.temperature) / 100.0
        quality_margin_low = (self.state.quality - bounds["quality"]["min"]) / 0.25
        
        # Combine into state vector
        state_vector = [
            temp_norm, energy_norm, quality_norm,
            fuel_norm, air_norm, feed_norm,
            temp_trend,
            *control_flat,
            stability,
            temp_margin_high,
            quality_margin_low
        ]
        
        return np.array(state_vector, dtype=np.float32)
    
    def predict_temperature_change(self, action: np.ndarray, dt: float = 1.0) -> float:
        """Fast 1-step temperature predictor for safety filter"""
        current_temp = self.state.temperature
        current_fuel = self.state.fuel_flow
        current_air = self.state.air_flow
        
        # Apply action deltas
        new_fuel = current_fuel * (1 + action[0])
        new_air = current_air * (1 + action[1])
        
        # Linearized temperature response (simplified for speed)
        fuel_effect = (new_fuel - current_fuel) * 2.5  # °C per t/h fuel
        air_effect = (new_air - current_air) * -0.8    # °C per Nm³/min air
        
        predicted_temp = current_temp + (fuel_effect + air_effect) * dt
        return predicted_temp
    
    def reset(self, seed: Optional[int] = None) -> KilnState:
        """Reset simulation to initial state"""
        if seed is not None:
            self.rng = np.random.RandomState(seed)
        
        self.state = KilnState(
            temperature=PROCESS_BOUNDS["temperature"]["nominal"],
            fuel_flow=PROCESS_BOUNDS["fuel_flow"]["nominal"], 
            air_flow=PROCESS_BOUNDS["air_flow"]["nominal"],
            feed_rate=PROCESS_BOUNDS["feed_rate"]["nominal"],
            energy=PROCESS_BOUNDS["energy"]["baseline"],
            quality=PROCESS_BOUNDS["quality"]["target"],
            sim_time=0.0
        )
        
        self.anomalies.clear()
        self.previous_control = [0.0, 0.0, 0.0]
        
        return self.state