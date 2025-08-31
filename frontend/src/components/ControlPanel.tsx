import React, { useState } from 'react';
import {
  Card,
  CardContent,
  Typography,
  Grid,
  TextField,
  Button,
  Alert
} from '@mui/material';
import { useAPI } from '../hooks/useAPI';

interface Props {
  disabled: boolean;
}

const ControlPanel: React.FC<Props> = ({ disabled }) => {
  const [adjustment, setAdjustment] = useState({
    fuel_delta_pct: 0,
    air_delta_pct: 0,
    feed_delta_pct: 0,
    reason: ''
  });
  const [message, setMessage] = useState<string>('');

  const { manualAdjustment } = useAPI();

  const handleAdjustment = async () => {
    try {
      await manualAdjustment(adjustment);
      setMessage('Manual adjustment applied successfully');
      setAdjustment({
        fuel_delta_pct: 0,
        air_delta_pct: 0,
        feed_delta_pct: 0,
        reason: ''
      });
    } catch (error) {
      setMessage(`Failed to apply adjustment: ${error}`);
    }
  };

  return (
    <Card>
      <CardContent>
        <Typography variant="h6" gutterBottom>
          Manual Control
        </Typography>

        {message && (
          <Alert severity="info" sx={{ mb: 2 }} onClose={() => setMessage('')}>
            {message}
          </Alert>
        )}

        <Grid container spacing={2}>
          <Grid item xs={12} sm={4}>
            <TextField
              label="Fuel Δ%"
              type="number"
              value={adjustment.fuel_delta_pct}
              onChange={(e) => setAdjustment(prev => ({
                ...prev,
                fuel_delta_pct: parseFloat(e.target.value) || 0
              }))}
              inputProps={{ min: -20, max: 20, step: 0.1 }}
              disabled={disabled}
              fullWidth
            />
          </Grid>
          <Grid item xs={12} sm={4}>
            <TextField
              label="Air Δ%"
              type="number"
              value={adjustment.air_delta_pct}
              onChange={(e) => setAdjustment(prev => ({
                ...prev,
                air_delta_pct: parseFloat(e.target.value) || 0
              }))}
              inputProps={{ min: -30, max: 30, step: 0.1 }}
              disabled={disabled}
              fullWidth
            />
          </Grid>
          <Grid item xs={12} sm={4}>
            <TextField
              label="Feed Δ%"
              type="number"
              value={adjustment.feed_delta_pct}
              onChange={(e) => setAdjustment(prev => ({
                ...prev,
                feed_delta_pct: parseFloat(e.target.value) || 0
              }))}
              inputProps={{ min: -10, max: 10, step: 0.1 }}
              disabled={disabled}
              fullWidth
            />
          </Grid>
          <Grid item xs={12}>
            <TextField
              label="Reason"
              value={adjustment.reason}
              onChange={(e) => setAdjustment(prev => ({
                ...prev,
                reason: e.target.value
              }))}
              disabled={disabled}
              fullWidth
              multiline
              rows={2}
            />
          </Grid>
          <Grid item xs={12}>
            <Button
              variant="contained"
              onClick={handleAdjustment}
              disabled={disabled || !adjustment.reason.trim()}
              fullWidth
            >
              Apply Manual Adjustment
            </Button>
          </Grid>
        </Grid>
      </CardContent>
    </Card>
  );
};

export default ControlPanel;