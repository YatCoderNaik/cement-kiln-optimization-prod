import React, { useState, useEffect } from 'react';
import {
  AppBar,
  Toolbar,
  Typography,
  Container,
  Grid,
  Card,
  CardContent,
  Button,
  Box,
  Chip,
  Alert,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
} from '@mui/material';
import {
  PlayArrow,
  Stop,
  Refresh,
  SmartToy,
  SmartToyOutlined,
  Warning,
  GetApp,
} from '@mui/icons-material';

import KPICards from './components/KPICards';
import ChartsPanel from './components/ChartsPanel';
import XAIPanel from './components/XAIPanel';
import ControlPanel from './components/ControlPanel';
import { useWebSocket } from './hooks/useWebSocket';
import { useAPI } from './hooks/useAPI';
import './App.css';

const App: React.FC = () => {
  // State management
  const [simulationStatus, setSimulationStatus] = useState({
    running: false,
    sessionId: null,
    simTime: 0,
    aiEnabled: false,
  });

  const [mlStatus, setMlStatus] = useState<{
    agentLoaded: boolean;
    agentTrained: boolean;
    loading: boolean;
    error: string | null;
  }>({
    agentLoaded: false,
    agentTrained: false,
    loading: true,
    error: null,
  });

  const [currentMetrics, setCurrentMetrics] = useState({
    energy: 120,
    temperature: 1450,
    quality: 0.90,
    fuelFlow: 30,
    airFlow: 120,
    feedRate: 220,
  });

  const [anomalyDialogOpen, setAnomalyDialogOpen] = useState(false);
  const [anomalyConfig, setAnomalyConfig] = useState({
    type: 'fuel_quality_drop',
    severity: 0.3,
    duration: 60,
  });

  const [alerts, setAlerts] = useState<string[]>([]);

  // Custom hooks
  const { messages, connectionStatus } = useWebSocket(
    process.env.REACT_APP_WS_URL || 'ws://localhost:8000'
  );
  
  const {
    startSimulation,
    stopSimulation,
    resetSimulation,
    enableAI,
    disableAI,
    injectAnomaly,
    exportSession,
    getStatus,
    getMlStatus,
  } = useAPI();

  // Handle WebSocket messages
  useEffect(() => {
    messages.forEach((message) => {
      switch (message.event) {
        case 'metrics_update':
          setCurrentMetrics({
            energy: message.metrics.energy,
            temperature: message.metrics.temperature,
            quality: message.metrics.quality,
            fuelFlow: message.metrics.fuel_flow,
            airFlow: message.metrics.air_flow,
            feedRate: message.metrics.feed_rate,
          });
          setSimulationStatus(prev => ({
            ...prev,
            sessionId: message.session_id,
            simTime: message.sim_time,
            aiEnabled: message.ai.enabled,
          }));
          break;

        case 'ai_explanation':
          // Handle AI explanations in XAI panel
          break;

        case 'anomaly_alert':
          setAlerts(prev => [
            ...prev,
            `${message.type} anomaly detected (severity: ${message.severity})`
          ]);
          break;

        default:
          break;
      }
    });
  }, [messages]);

  // Fetch initial status
  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const status = await getStatus();
        setSimulationStatus({
          running: status.running,
          sessionId: status.session_id,
          simTime: status.sim_time,
          aiEnabled: status.ai_enabled,
        });
      } catch (error) {
        console.error('Failed to fetch status:', error);
      }
    };

    fetchStatus();
    const interval = setInterval(fetchStatus, 5000); // Update every 5 seconds
    return () => clearInterval(interval);
  }, [getStatus]);

  // Monitor ML component status
  useEffect(() => {
    const fetchMlStatus = async () => {
      try {
        const mlData = await getMlStatus();
        setMlStatus({
          agentLoaded: mlData.agent_instance_exists || false,
          agentTrained: mlData.agent_trained || false,
          loading: !mlData.agent_trained,
          error: mlData.error || mlData.get_agent_error || null,
        });
      } catch (error) {
        console.error('Failed to fetch ML status:', error);
        setMlStatus(prev => ({
          ...prev,
          error: 'Failed to check ML status',
          loading: false,
        }));
      }
    };

    fetchMlStatus();
    // Check ML status more frequently during loading
    const interval = setInterval(fetchMlStatus, mlStatus.loading ? 2000 : 10000);
    return () => clearInterval(interval);
  }, [getMlStatus, mlStatus.loading]);

  // Handlers
  const handleStartSimulation = async () => {
    try {
      await startSimulation({
        scenario: 'baseline',
        seed: 42,
      });
      setAlerts(prev => [...prev, 'Simulation started']);
    } catch (error) {
      setAlerts(prev => [...prev, `Failed to start simulation: ${error}`]);
    }
  };

  const handleStopSimulation = async () => {
    try {
      await stopSimulation();
      setAlerts(prev => [...prev, 'Simulation stopped']);
    } catch (error) {
      setAlerts(prev => [...prev, `Failed to stop simulation: ${error}`]);
    }
  };

  const handleResetSimulation = async () => {
    try {
      await resetSimulation();
      setAlerts(prev => [...prev, 'Simulation reset']);
    } catch (error) {
      setAlerts(prev => [...prev, `Failed to reset simulation: ${error}`]);
    }
  };

  const handleToggleAI = async () => {
    try {
      if (simulationStatus.aiEnabled) {
        await disableAI();
        setAlerts(prev => [...prev, 'AI control disabled']);
      } else {
        // Check ML status before enabling
        if (!mlStatus.agentTrained) {
          const statusMsg = mlStatus.loading ? 
            'ML agent is still loading. Please wait...' :
            `ML agent error: ${mlStatus.error || 'Agent not ready'}`;
          setAlerts(prev => [...prev, `Cannot enable AI: ${statusMsg}`]);
          return;
        }
        
        await enableAI();
        setAlerts(prev => [...prev, 'AI control enabled']);
      }
    } catch (error: any) {
      const errorMsg = error?.response?.data?.detail || error?.message || 'Unknown error';
      if (simulationStatus.aiEnabled) {
        setAlerts(prev => [...prev, `Failed to disable AI: ${errorMsg}`]);
      } else {
        setAlerts(prev => [...prev, `Failed to enable AI: ${errorMsg}`]);
      }
    }
  };

  const handleInjectAnomaly = async () => {
    try {
      await injectAnomaly(anomalyConfig);
      setAnomalyDialogOpen(false);
      setAlerts(prev => [...prev, `Injected ${anomalyConfig.type} anomaly`]);
    } catch (error) {
      setAlerts(prev => [...prev, `Failed to inject anomaly: ${error}`]);
    }
  };

  const handleExportSession = async () => {
    try {
      await exportSession('csv');
      setAlerts(prev => [...prev, 'Session data exported']);
    } catch (error) {
      setAlerts(prev => [...prev, `Export failed: ${error}`]);
    }
  };

  const dismissAlert = (index: number) => {
    setAlerts(prev => prev.filter((_, i) => i !== index));
  };

  return (
    <div className="App">
      {/* App Bar */}
      <AppBar position="static">
        <Toolbar>
          <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>
            Kiln Optimization Dashboard
          </Typography>
          
          {/* Status Indicators */}
          <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
            <Chip 
              label={simulationStatus.running ? 'Running' : 'Stopped'}
              color={simulationStatus.running ? 'success' : 'default'}
              size="small"
            />
            <Chip 
              icon={simulationStatus.aiEnabled ? <SmartToy /> : <SmartToyOutlined />}
              label={simulationStatus.aiEnabled ? 'AI On' : 'AI Off'}
              color={simulationStatus.aiEnabled ? 'secondary' : 'default'}
              size="small"
            />
            {/* ML Status Indicator */}
            <Chip 
              label={mlStatus.loading ? 'ML Loading...' : mlStatus.agentTrained ? 'ML Ready' : 'ML Error'}
              color={mlStatus.agentTrained ? 'success' : mlStatus.loading ? 'warning' : 'error'}
              size="small"
              icon={mlStatus.loading ? <div className="loading">🤖</div> : mlStatus.agentTrained ? <SmartToy /> : <Warning />}
            />
            <Chip 
              label={connectionStatus}
              color={connectionStatus === 'Connected' ? 'success' : 'error'}
              size="small"
            />
          </Box>
        </Toolbar>
      </AppBar>

      <Container maxWidth="xl" sx={{ mt: 2 }}>
        {/* Alerts */}
        {alerts.map((alert, index) => (
          <Alert 
            key={index} 
            severity="info" 
            onClose={() => dismissAlert(index)}
            sx={{ mb: 1 }}
          >
            {alert}
          </Alert>
        ))}

        <Grid container spacing={3}>
          {/* KPI Cards */}
          <Grid item xs={12}>
            <KPICards metrics={currentMetrics} />
          </Grid>

          {/* Control Panel */}
          <Grid item xs={12} md={4}>
            <Card>
              <CardContent>
                <Typography variant="h6" gutterBottom>
                  Simulation Control
                </Typography>
                
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
                  <Button
                    variant="contained"
                    startIcon={<PlayArrow />}
                    onClick={handleStartSimulation}
                    disabled={simulationStatus.running}
                    fullWidth
                  >
                    Start Simulation
                  </Button>
                  
                  <Button
                    variant="outlined"
                    startIcon={<Stop />}
                    onClick={handleStopSimulation}
                    disabled={!simulationStatus.running}
                    fullWidth
                  >
                    Stop Simulation
                  </Button>
                  
                  <Button
                    variant="outlined"
                    startIcon={<Refresh />}
                    onClick={handleResetSimulation}
                    disabled={!simulationStatus.running}
                    fullWidth
                  >
                    Reset Session
                  </Button>
                  
                  <Button
                    variant={simulationStatus.aiEnabled ? 'contained' : 'outlined'}
                    startIcon={simulationStatus.aiEnabled ? <SmartToy /> : <SmartToyOutlined />}
                    onClick={handleToggleAI}
                    disabled={!simulationStatus.running || (!mlStatus.agentTrained && !simulationStatus.aiEnabled)}
                    fullWidth
                    color="secondary"
                    title={!mlStatus.agentTrained ? `ML Agent Status: ${mlStatus.loading ? 'Loading...' : mlStatus.error || 'Not Ready'}` : ''}
                  >
                    {simulationStatus.aiEnabled ? 'Disable AI' : 
                     mlStatus.loading ? 'AI Loading...' :
                     mlStatus.agentTrained ? 'Enable AI' : 'AI Not Ready'}
                  </Button>
                  
                  <Button
                    variant="outlined"
                    startIcon={<Warning />}
                    onClick={() => setAnomalyDialogOpen(true)}
                    disabled={!simulationStatus.running}
                    fullWidth
                    color="warning"
                  >
                    Inject Anomaly
                  </Button>
                  
                  <Button
                    variant="outlined"
                    startIcon={<GetApp />}
                    onClick={handleExportSession}
                    disabled={!simulationStatus.sessionId}
                    fullWidth
                  >
                    Export Data
                  </Button>
                </Box>

                {/* Session Info */}
                {simulationStatus.sessionId && (
                  <Box sx={{ mt: 2, p: 1, bgcolor: 'grey.100', borderRadius: 1 }}>
                    <Typography variant="caption" display="block">
                      Session: {simulationStatus.sessionId}
                    </Typography>
                    <Typography variant="caption" display="block">
                      Sim Time: {Math.floor(simulationStatus.simTime)}s
                    </Typography>
                  </Box>
                )}

                {/* ML Status Info */}
                <Box sx={{ mt: 2, p: 1, bgcolor: mlStatus.agentTrained ? 'success.light' : mlStatus.loading ? 'warning.light' : 'error.light', borderRadius: 1, opacity: 0.7 }}>
                  <Typography variant="caption" display="block" fontWeight="bold">
                    🤖 ML Agent Status
                  </Typography>
                  <Typography variant="caption" display="block">
                    Status: {mlStatus.loading ? '⏳ Loading...' : mlStatus.agentTrained ? '✅ Ready' : '❌ Error'}
                  </Typography>
                  {mlStatus.error && (
                    <Typography variant="caption" display="block" color="error">
                      Error: {mlStatus.error}
                    </Typography>
                  )}
                  {mlStatus.loading && (
                    <Typography variant="caption" display="block">
                      Please wait for SAC agent initialization...
                    </Typography>
                  )}
                </Box>
              </CardContent>
            </Card>
          </Grid>

          {/* Manual Control Panel */}
          <Grid item xs={12} md={8}>
            <ControlPanel disabled={!simulationStatus.running} />
          </Grid>

          {/* Charts */}
          <Grid item xs={12}>
            <ChartsPanel sessionId={simulationStatus.sessionId} />
          </Grid>

          {/* XAI Panel */}
          <Grid item xs={12}>
            <XAIPanel sessionId={simulationStatus.sessionId} />
          </Grid>
        </Grid>
      </Container>

      {/* Anomaly Injection Dialog */}
      <Dialog 
        open={anomalyDialogOpen} 
        onClose={() => setAnomalyDialogOpen(false)}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>Inject Anomaly</DialogTitle>
        <DialogContent>
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, pt: 1 }}>
            <FormControl fullWidth>
              <InputLabel>Anomaly Type</InputLabel>
              <Select
                value={anomalyConfig.type}
                onChange={(e) => setAnomalyConfig(prev => ({
                  ...prev,
                  type: e.target.value
                }))}
              >
                <MenuItem value="fuel_quality_drop">Fuel Quality Drop</MenuItem>
                <MenuItem value="air_restriction">Air Restriction</MenuItem>
                <MenuItem value="feed_blockage">Feed Blockage</MenuItem>
              </Select>
            </FormControl>
            
            <TextField
              label="Severity (0.1 - 1.0)"
              type="number"
              value={anomalyConfig.severity}
              onChange={(e) => setAnomalyConfig(prev => ({
                ...prev,
                severity: parseFloat(e.target.value)
              }))}
              inputProps={{ min: 0.1, max: 1.0, step: 0.1 }}
              fullWidth
            />
            
            <TextField
              label="Duration (seconds)"
              type="number"
              value={anomalyConfig.duration}
              onChange={(e) => setAnomalyConfig(prev => ({
                ...prev,
                duration: parseInt(e.target.value)
              }))}
              inputProps={{ min: 10, max: 300 }}
              fullWidth
            />
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setAnomalyDialogOpen(false)}>Cancel</Button>
          <Button onClick={handleInjectAnomaly} variant="contained" color="warning">
            Inject Anomaly
          </Button>
        </DialogActions>
      </Dialog>
    </div>
  );
};

export default App;