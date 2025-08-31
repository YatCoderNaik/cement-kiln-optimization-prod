import { useCallback } from 'react';
import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_URL || '';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
});

interface SimulationConfig {
  scenario?: string;
  seed?: number;
  config?: any;
}

interface AnomalyConfig {
  type: string;
  severity: number;
  duration: number;
}

interface ManualAdjustment {
  fuel_delta_pct: number;
  air_delta_pct: number;
  feed_delta_pct: number;
  reason: string;
}

export const useAPI = () => {
  const startSimulation = useCallback(async (config: SimulationConfig) => {
    const response = await api.post('/api/simulation/start', config);
    return response.data;
  }, []);

  const stopSimulation = useCallback(async () => {
    const response = await api.post('/api/simulation/stop');
    return response.data;
  }, []);

  const resetSimulation = useCallback(async () => {
    const response = await api.post('/api/simulation/reset');
    return response.data;
  }, []);

  const getStatus = useCallback(async () => {
    const response = await api.get('/api/simulation/status');
    return response.data;
  }, []);

  const getMlStatus = useCallback(async () => {
    const response = await api.get('/api/debug/ml-status');
    return response.data;
  }, []);

  const enableAI = useCallback(async () => {
    const response = await api.post('/api/control/enable-ai');
    return response.data;
  }, []);

  const disableAI = useCallback(async () => {
    const response = await api.post('/api/control/disable-ai');
    return response.data;
  }, []);

  const manualAdjustment = useCallback(async (adjustment: ManualAdjustment) => {
    const response = await api.post('/api/control/manual-adjustment', adjustment);
    return response.data;
  }, []);

  const injectAnomaly = useCallback(async (anomaly: AnomalyConfig) => {
    const response = await api.post('/api/control/inject-anomaly', anomaly);
    return response.data;
  }, []);

  const getCurrentMetrics = useCallback(async () => {
    const response = await api.get('/api/data/current-metrics');
    return response.data;
  }, []);

  const getTimeSeries = useCallback(async (params?: any) => {
    const response = await api.get('/api/data/time-series', { params });
    return response.data;
  }, []);

  const exportSession = useCallback(async (format: string = 'csv') => {
    const response = await api.get('/api/data/export-current', {
      params: { format },
      responseType: 'blob',
    });
    
    // Create download link
    const blob = new Blob([response.data]);
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `kiln_session_${new Date().toISOString().split('T')[0]}.${format}`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
    
    return response.data;
  }, []);

  const getAIExplanations = useCallback(async (sessionId?: string) => {
    const response = await api.get('/api/data/ai-explanations', {
      params: { session_id: sessionId }
    });
    return response.data;
  }, []);

  const getStatistics = useCallback(async (sessionId?: string) => {
    const response = await api.get('/api/data/statistics', {
      params: { session_id: sessionId }
    });
    return response.data;
  }, []);

  return {
    startSimulation,
    stopSimulation,
    resetSimulation,
    getStatus,
    getMlStatus,
    enableAI,
    disableAI,
    manualAdjustment,
    injectAnomaly,
    getCurrentMetrics,
    getTimeSeries,
    exportSession,
    getAIExplanations,
    getStatistics,
  };
};