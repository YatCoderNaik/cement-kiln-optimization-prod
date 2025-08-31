import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from typing import Dict, List, Tuple, Any, Optional
import logging
from dataclasses import dataclass
from collections import deque
import json

from app.simulation.kiln_model import KilnSimulator, KilnState
from app.simulation.kiln_model import PROCESS_BOUNDS

logger = logging.getLogger(__name__)

@dataclass
class ExplanationResult:
    """Result of XAI analysis"""
    action_type: str
    action_values: Dict[str, float]
    top_features: List[str]
    feature_importance: Dict[str, float]
    counterfactual: Dict[str, float]
    explanation_text: str
    confidence_score: float

class ActionClassifier:
    """Classify RL actions into interpretable categories"""
    
    ACTION_TEMPLATES = {
        "fuel_reduce": "Reduced fuel by {fuel_pct:.1f}% to save {energy_pct:.1f}% energy",
        "fuel_increase": "Increased fuel by {fuel_pct:.1f}% to improve temperature control",
        "air_increase": "Increased air by {air_pct:.1f}% to cool process and optimize energy",
        "air_reduce": "Reduced air by {air_pct:.1f}% to maintain temperature stability",
        "feed_adjust": "Adjusted feed rate by {feed_pct:.1f}% to balance production and quality",
        "stability_control": "Made small adjustments to maintain process stability",
        "quality_recovery": "Adjusted parameters to recover clinker quality",
        "emergency_action": "Applied emergency corrections for safety"
    }
    
    @staticmethod
    def classify_action(action: np.ndarray, state: KilnState, safety_intervention: Optional[str] = None) -> str:
        """Classify action into interpretable category"""
        
        if safety_intervention:
            if "emergency" in safety_intervention:
                return "emergency_action"
            elif "quality" in safety_intervention:
                return "quality_recovery"
        
        fuel_change, air_change, feed_change = action
        
        # Determine primary action
        abs_changes = np.abs(action)
        dominant_idx = np.argmax(abs_changes)
        
        if abs_changes[dominant_idx] < 0.02:  # Small changes
            return "stability_control"
        
        if dominant_idx == 0:  # Fuel dominant
            return "fuel_reduce" if fuel_change < 0 else "fuel_increase"
        elif dominant_idx == 1:  # Air dominant
            return "air_increase" if air_change > 0 else "air_reduce"
        else:  # Feed dominant
            return "feed_adjust"

class FeatureImportanceAnalyzer:
    """Analyze feature importance using surrogate model"""
    
    STATE_FEATURE_NAMES = [
        "temperature_norm", "energy_norm", "quality_norm",
        "fuel_norm", "air_norm", "feed_norm",
        "temp_trend", "control_history_1", "control_history_2", 
        "control_history_3", "control_history_4", "control_history_5",
        "control_history_6", "stability", "temp_margin", "quality_margin"
    ]
    
    def __init__(self, buffer_size: int = 1000):
        self.buffer_size = buffer_size
        self.state_buffer = deque(maxlen=buffer_size)
        self.action_buffer = deque(maxlen=buffer_size)
        self.surrogate_model = RandomForestRegressor(
            n_estimators=50,
            max_depth=10,
            random_state=42,
            n_jobs=-1
        )
        self.model_trained = False
        
    def add_experience(self, state: np.ndarray, action: np.ndarray):
        """Add state-action pair to training buffer"""
        self.state_buffer.append(state.copy())
        self.action_buffer.append(action.copy())
        
        # Retrain model periodically
        if len(self.state_buffer) >= 100 and len(self.state_buffer) % 50 == 0:
            self._train_surrogate_model()
    
    def _train_surrogate_model(self):
        """Train surrogate model on collected data"""
        if len(self.state_buffer) < 50:
            return
            
        try:
            X = np.array(list(self.state_buffer))
            y = np.array(list(self.action_buffer))
            
            # Train separate model for each action dimension
            self.fuel_model = RandomForestRegressor(n_estimators=50, max_depth=10, random_state=42)
            self.air_model = RandomForestRegressor(n_estimators=50, max_depth=10, random_state=42)
            self.feed_model = RandomForestRegressor(n_estimators=50, max_depth=10, random_state=42)
            
            self.fuel_model.fit(X, y[:, 0])
            self.air_model.fit(X, y[:, 1])
            self.feed_model.fit(X, y[:, 2])
            
            self.model_trained = True
            logger.debug("Surrogate model retrained with {} samples".format(len(X)))
            
        except Exception as e:
            logger.warning(f"Failed to train surrogate model: {e}")
    
    def get_feature_importance(self, state: np.ndarray, action: np.ndarray) -> Dict[str, float]:
        """Get feature importance for current action"""
        if not self.model_trained:
            return self._get_default_importance(state, action)
        
        try:
            # Get feature importance for dominant action dimension
            dominant_idx = np.argmax(np.abs(action))
            
            if dominant_idx == 0:
                model = self.fuel_model
            elif dominant_idx == 1:
                model = self.air_model
            else:
                model = self.feed_model
            
            # Get feature importances
            importances = model.feature_importances_
            
            # Create importance dictionary
            importance_dict = {}
            for i, name in enumerate(self.STATE_FEATURE_NAMES):
                if i < len(importances):
                    importance_dict[name] = float(importances[i])
                else:
                    importance_dict[name] = 0.0
            
            return importance_dict
            
        except Exception as e:
            logger.warning(f"Feature importance calculation failed: {e}")
            return self._get_default_importance(state, action)
    
    def _get_default_importance(self, state: np.ndarray, action: np.ndarray) -> Dict[str, float]:
        """Fallback feature importance based on heuristics"""
        importance = {}
        
        # Default importance based on action type
        dominant_idx = np.argmax(np.abs(action))
        
        if dominant_idx == 0:  # Fuel action
            importance = {
                "temperature_norm": 0.3,
                "energy_norm": 0.25,
                "quality_norm": 0.2,
                "temp_trend": 0.15,
                "stability": 0.1
            }
        elif dominant_idx == 1:  # Air action
            importance = {
                "temperature_norm": 0.35,
                "temp_trend": 0.2,
                "air_norm": 0.15,
                "energy_norm": 0.15,
                "temp_margin": 0.15
            }
        else:  # Feed action
            importance = {
                "quality_norm": 0.3,
                "feed_norm": 0.25,
                "energy_norm": 0.2,
                "stability": 0.15,
                "quality_margin": 0.1
            }
        
        # Fill remaining features with small values
        for name in self.STATE_FEATURE_NAMES:
            if name not in importance:
                importance[name] = 0.0
        
        return importance

class CounterfactualAnalyzer:
    """Analyze counterfactual outcomes"""
    
    def __init__(self, simulator: KilnSimulator):
        self.simulator = simulator
    
    def analyze_counterfactual(self, current_state: KilnState, action: np.ndarray) -> Dict[str, float]:
        """Analyze what would happen without the action"""
        
        # Save current simulator state
        original_state = self._copy_state(current_state)
        
        # Simulate with no action (baseline)
        self.simulator.state = self._copy_state(current_state)
        no_action_state = self.simulator.step(np.zeros(3), dt=1.0)
        
        # Simulate with the action
        self.simulator.state = self._copy_state(current_state)
        with_action_state = self.simulator.step(action, dt=1.0)
        
        # Calculate differences
        energy_delta_pct = ((no_action_state.energy - with_action_state.energy) 
                           / no_action_state.energy) * 100
        
        quality_delta = with_action_state.quality - no_action_state.quality
        temp_delta = with_action_state.temperature - no_action_state.temperature
        
        # Restore original state
        self.simulator.state = original_state
        
        return {
            "energy_delta_pct": float(energy_delta_pct),
            "quality_delta": float(quality_delta),
            "temperature_delta": float(temp_delta),
            "baseline_energy": float(no_action_state.energy),
            "optimized_energy": float(with_action_state.energy)
        }
    
    def _copy_state(self, state: KilnState) -> KilnState:
        """Create a deep copy of kiln state"""
        return KilnState(
            temperature=state.temperature,
            fuel_flow=state.fuel_flow,
            air_flow=state.air_flow,
            feed_rate=state.feed_rate,
            energy=state.energy,
            quality=state.quality,
            sim_time=state.sim_time,
            temperature_history=state.temperature_history.copy(),
            control_history=state.control_history.copy()
        )

class ExplainableAI:
    """Main XAI engine combining all analysis components"""
    
    def __init__(self, simulator: KilnSimulator):
        self.simulator = simulator
        self.feature_analyzer = FeatureImportanceAnalyzer()
        self.counterfactual_analyzer = CounterfactualAnalyzer(simulator)
        self.action_classifier = ActionClassifier()
        
    def explain_action(
        self,
        state: KilnState,
        state_vector: np.ndarray,
        action: np.ndarray,
        safety_intervention: Optional[str] = None
    ) -> ExplanationResult:
        """Generate comprehensive explanation for an action"""
        
        # Classify action type
        action_type = self.action_classifier.classify_action(action, state, safety_intervention)
        
        # Add to feature analyzer buffer
        self.feature_analyzer.add_experience(state_vector, action)
        
        # Get feature importance
        feature_importance = self.feature_analyzer.get_feature_importance(state_vector, action)
        top_features = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)[:3]
        top_feature_names = [name for name, _ in top_features]
        
        # Counterfactual analysis
        counterfactual = self.counterfactual_analyzer.analyze_counterfactual(state, action)
        
        # Generate explanation text
        explanation_text = self._generate_explanation_text(
            action_type, action, state, counterfactual, safety_intervention
        )
        
        # Calculate confidence score (simplified)
        confidence_score = self._calculate_confidence(action, state, safety_intervention)
        
        # Action values dictionary
        action_values = {
            "fuel_pct": float(action[0] * 100),
            "air_pct": float(action[1] * 100),
            "feed_pct": float(action[2] * 100)
        }
        
        return ExplanationResult(
            action_type=action_type,
            action_values=action_values,
            top_features=top_feature_names,
            feature_importance=feature_importance,
            counterfactual=counterfactual,
            explanation_text=explanation_text,
            confidence_score=confidence_score
        )
    
    def _generate_explanation_text(
        self,
        action_type: str,
        action: np.ndarray,
        state: KilnState,
        counterfactual: Dict[str, float],
        safety_intervention: Optional[str]
    ) -> str:
        """Generate human-readable explanation text"""
        
        fuel_pct = action[0] * 100
        air_pct = action[1] * 100
        feed_pct = action[2] * 100
        energy_savings = counterfactual.get("energy_delta_pct", 0)
        
        # Base template
        if action_type in ActionClassifier.ACTION_TEMPLATES:
            base_text = ActionClassifier.ACTION_TEMPLATES[action_type].format(
                fuel_pct=abs(fuel_pct),
                air_pct=abs(air_pct),
                feed_pct=abs(feed_pct),
                energy_pct=abs(energy_savings)
            )
        else:
            base_text = f"Adjusted fuel by {fuel_pct:.1f}%, air by {air_pct:.1f}%, feed by {feed_pct:.1f}%"
        
        # Add context based on current state
        context_parts = []
        
        if energy_savings > 1.0:
            context_parts.append(f"saving {energy_savings:.1f}% energy")
        elif energy_savings < -1.0:
            context_parts.append(f"accepting {abs(energy_savings):.1f}% energy increase for stability")
        
        if state.quality < PROCESS_BOUNDS["quality"]["target"]:
            context_parts.append(f"while maintaining quality at {state.quality:.2f}")
        
        if safety_intervention:
            context_parts.append("with safety intervention applied")
        
        # Combine text
        if context_parts:
            full_text = base_text + " " + ", ".join(context_parts) + "."
        else:
            full_text = base_text + "."
        
        return full_text
    
    def _calculate_confidence(
        self,
        action: np.ndarray,
        state: KilnState,
        safety_intervention: Optional[str]
    ) -> float:
        """Calculate confidence score for the explanation"""
        
        confidence = 0.8  # Base confidence
        
        # Reduce confidence for safety interventions
        if safety_intervention:
            confidence *= 0.6
        
        # Reduce confidence for extreme actions
        max_action = np.max(np.abs(action))
        if max_action > 0.1:
            confidence *= (1.0 - (max_action - 0.1) * 2)
        
        # Reduce confidence when far from target conditions
        temp_target = PROCESS_BOUNDS["temperature"]["nominal"]
        temp_deviation = abs(state.temperature - temp_target) / 100.0
        confidence *= max(0.4, 1.0 - temp_deviation * 0.5)
        
        # Check model training status
        if not self.feature_analyzer.model_trained:
            confidence *= 0.7
        
        return max(0.3, min(0.99, confidence))
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get XAI system status information"""
        return {
            "feature_analyzer_samples": len(self.feature_analyzer.state_buffer),
            "model_trained": self.feature_analyzer.model_trained,
            "buffer_size": self.feature_analyzer.buffer_size,
            "available_explanations": list(ActionClassifier.ACTION_TEMPLATES.keys())
        }

# Global XAI instance
_xai_instance = None

def get_xai_engine(simulator: KilnSimulator) -> ExplainableAI:
    """Get global XAI engine instance"""
    global _xai_instance
    
    if _xai_instance is None:
        _xai_instance = ExplainableAI(simulator)
    
    return _xai_instance

def reset_xai_engine():
    """Reset global XAI engine"""
    global _xai_instance
    _xai_instance = None