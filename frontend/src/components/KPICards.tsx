import React from 'react';
import { Grid, Card, CardContent, Typography, Box, Chip } from '@mui/material';
import { TrendingDown, TrendingUp, TrendingFlat } from '@mui/icons-material';

interface Metrics {
  energy: number;
  temperature: number;
  quality: number;
  fuelFlow: number;
  airFlow: number;
  feedRate: number;
}

interface Props {
  metrics: Metrics;
}

const KPICards: React.FC<Props> = ({ metrics }) => {
  const getTrendIcon = (value: number, target: number, reverse = false) => {
    const diff = reverse ? target - value : value - target;
    if (Math.abs(diff) < 0.1) return <TrendingFlat />;
    return diff > 0 ? <TrendingUp /> : <TrendingDown />;
  };

  const getStatusColor = (value: number, min: number, max: number, target?: number): 'success' | 'warning' | 'error' | 'default' => {
    if (target) {
      const deviation = Math.abs(value - target) / target;
      if (deviation < 0.05) return 'success';
      if (deviation < 0.1) return 'warning';
      return 'error';
    }
    if (value < min || value > max) return 'error';
    if (value < min * 1.1 || value > max * 0.9) return 'warning';
    return 'success';
  };

  const kpis = [
    {
      title: 'Energy Consumption',
      value: metrics.energy.toFixed(1),
      unit: 'kWh/ton',
      target: 120,
      min: 80,
      max: 150,
      reverse: true, // Lower is better
      icon: getTrendIcon(metrics.energy, 120, true),
      color: getStatusColor(metrics.energy, 80, 150, 120)
    },
    {
      title: 'Temperature',
      value: metrics.temperature.toFixed(0),
      unit: '°C',
      target: 1450,
      min: 1300,
      max: 1600,
      icon: getTrendIcon(metrics.temperature, 1450),
      color: getStatusColor(metrics.temperature, 1300, 1600, 1450)
    },
    {
      title: 'Clinker Quality',
      value: metrics.quality.toFixed(3),
      unit: 'index',
      target: 0.90,
      min: 0.75,
      max: 1.0,
      icon: getTrendIcon(metrics.quality, 0.90),
      color: getStatusColor(metrics.quality, 0.75, 1.0, 0.90)
    },
    {
      title: 'Fuel Flow',
      value: metrics.fuelFlow.toFixed(1),
      unit: 't/h',
      target: 30,
      min: 20,
      max: 40,
      icon: getTrendIcon(metrics.fuelFlow, 30),
      color: getStatusColor(metrics.fuelFlow, 20, 40)
    },
    {
      title: 'Air Flow',
      value: metrics.airFlow.toFixed(0),
      unit: 'Nm³/min',
      target: 120,
      min: 80,
      max: 160,
      icon: getTrendIcon(metrics.airFlow, 120),
      color: getStatusColor(metrics.airFlow, 80, 160)
    },
    {
      title: 'Feed Rate',
      value: metrics.feedRate.toFixed(0),
      unit: 't/h',
      target: 220,
      min: 180,
      max: 250,
      icon: getTrendIcon(metrics.feedRate, 220),
      color: getStatusColor(metrics.feedRate, 180, 250)
    }
  ];

  return (
    <Grid container spacing={2}>
      {kpis.map((kpi, index) => (
        <Grid item xs={12} sm={6} md={4} lg={2} key={index}>
          <Card>
            <CardContent>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                <Box>
                  <Typography variant="h4" component="div" color={`${kpi.color}.main`}>
                    {kpi.value}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {kpi.unit}
                  </Typography>
                </Box>
                <Box sx={{ color: `${kpi.color}.main` }}>
                  {kpi.icon}
                </Box>
              </Box>
              
              <Typography variant="subtitle2" sx={{ mt: 1 }}>
                {kpi.title}
              </Typography>
              
              <Box sx={{ mt: 1 }}>
                <Chip 
                  label={`Target: ${kpi.target} ${kpi.unit}`}
                  size="small"
                  color={kpi.color}
                  variant="outlined"
                />
              </Box>
            </CardContent>
          </Card>
        </Grid>
      ))}
    </Grid>
  );
};

export default KPICards;