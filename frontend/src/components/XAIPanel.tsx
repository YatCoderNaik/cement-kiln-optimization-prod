import React, { useState, useEffect, useCallback } from 'react';
import {
  Card,
  CardContent,
  Typography,
  List,
  ListItem,
  ListItemText,
  Chip,
  Box,
  Alert,
  Divider,
  LinearProgress
} from '@mui/material';
import { SmartToy, TrendingUp, TrendingDown } from '@mui/icons-material';
import { useAPI } from '../hooks/useAPI';

interface Props {
  sessionId: string | null;
}

interface Explanation {
  timestamp: string;
  sim_time: number;
  action_type: string;
  explanation: string;
  confidence_score: number;
  counterfactual?: {
    energy_delta_pct?: number;
    quality_delta?: number;
  };
  top_features?: string[];
}

const XAIPanel: React.FC<Props> = ({ sessionId }) => {
  const [explanations, setExplanations] = useState<Explanation[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>('');

  const { getAIExplanations } = useAPI();

  const fetchExplanations = useCallback(async () => {
    if (!sessionId) return;

    try {
      setLoading(true);
      const result = await getAIExplanations(sessionId);
      setExplanations(result.explanations || []);
      setError('');
    } catch (err) {
      setError('Failed to fetch AI explanations');
    } finally {
      setLoading(false);
    }
  }, [sessionId, getAIExplanations]);

  useEffect(() => {
    if (sessionId) {
      fetchExplanations();
      const interval = setInterval(fetchExplanations, 10000); // Update every 10 seconds
      return () => clearInterval(interval);
    }
  }, [sessionId, fetchExplanations]);

  const getActionTypeColor = (actionType: string) => {
    switch (actionType) {
      case 'fuel_reduce':
      case 'fuel_increase':
        return 'primary';
      case 'air_increase':
      case 'air_reduce':
        return 'secondary';
      case 'feed_adjust':
        return 'info';
      case 'emergency_action':
        return 'error';
      default:
        return 'default';
    }
  };

  const formatActionType = (actionType: string) => {
    return actionType
      .split('_')
      .map(word => word.charAt(0).toUpperCase() + word.slice(1))
      .join(' ');
  };

  const getConfidenceColor = (confidence: number) => {
    if (confidence >= 0.8) return 'success';
    if (confidence >= 0.6) return 'warning';
    return 'error';
  };

  if (!sessionId) {
    return (
      <Card>
        <CardContent>
          <Typography variant="h6" gutterBottom sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <SmartToy />
            AI Explanations
          </Typography>
          <Alert severity="info">
            Enable AI control to see explanation logs
          </Alert>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardContent>
        <Typography variant="h6" gutterBottom sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <SmartToy />
          AI Explanations
          {loading && <LinearProgress sx={{ width: 100, ml: 2 }} />}
        </Typography>

        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}

        {explanations.length === 0 ? (
          <Alert severity="info">
            {loading ? 'Loading explanations...' : 'No AI explanations available yet. Enable AI control to see real-time decision logs.'}
          </Alert>
        ) : (
          <List sx={{ maxHeight: 400, overflow: 'auto' }}>
            {explanations.slice(0, 10).map((explanation, index) => (
              <React.Fragment key={index}>
                <ListItem alignItems="flex-start" sx={{ px: 0 }}>
                  <ListItemText
                    primary={
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                        <Chip
                          label={formatActionType(explanation.action_type)}
                          color={getActionTypeColor(explanation.action_type)}
                          size="small"
                        />
                        <Typography variant="caption" color="text.secondary">
                          T+{Math.floor(explanation.sim_time)}s
                        </Typography>
                      </Box>
                    }
                    secondary={
                      <Box>
                        <Typography variant="body2" sx={{ mb: 1 }}>
                          {explanation.explanation}
                        </Typography>

                        {/* Confidence Score */}
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                          <Typography variant="caption">Confidence:</Typography>
                          <Chip
                            label={`${Math.round(explanation.confidence_score * 100)}%`}
                            color={getConfidenceColor(explanation.confidence_score)}
                            size="small"
                            variant="outlined"
                          />
                        </Box>

                        {/* Counterfactual Analysis */}
                        {explanation.counterfactual && (
                          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mb: 1 }}>
                            {explanation.counterfactual.energy_delta_pct !== undefined && (
                              <Chip
                                icon={explanation.counterfactual.energy_delta_pct > 0 ? <TrendingUp /> : <TrendingDown />}
                                label={`Energy: ${explanation.counterfactual.energy_delta_pct.toFixed(1)}%`}
                                size="small"
                                color={explanation.counterfactual.energy_delta_pct > 0 ? 'success' : 'default'}
                                variant="outlined"
                              />
                            )}
                            {explanation.counterfactual.quality_delta !== undefined && (
                              <Chip
                                icon={explanation.counterfactual.quality_delta > 0 ? <TrendingUp /> : <TrendingDown />}
                                label={`Quality: ${explanation.counterfactual.quality_delta.toFixed(3)}`}
                                size="small"
                                color={explanation.counterfactual.quality_delta >= 0 ? 'success' : 'warning'}
                                variant="outlined"
                              />
                            )}
                          </Box>
                        )}

                        {/* Top Features */}
                        {explanation.top_features && explanation.top_features.length > 0 && (
                          <Box>
                            <Typography variant="caption" color="text.secondary">
                              Key factors: {explanation.top_features.slice(0, 3).join(', ')}
                            </Typography>
                          </Box>
                        )}
                      </Box>
                    }
                  />
                </ListItem>
                {index < explanations.length - 1 && <Divider />}
              </React.Fragment>
            ))}
          </List>
        )}

        {explanations.length > 10 && (
          <Typography variant="caption" color="text.secondary" sx={{ mt: 1, display: 'block' }}>
            Showing latest 10 explanations of {explanations.length} total
          </Typography>
        )}
      </CardContent>
    </Card>
  );
};

export default XAIPanel;