import React, { useState, useEffect, useCallback } from 'react';
import {
  Card,
  CardContent,
  Typography,
  Box,
  Tabs,
  Tab,
  Alert
} from '@mui/material';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  TimeScale,
} from 'chart.js';
import { Line } from 'react-chartjs-2';
import 'chartjs-adapter-date-fns';
import { useAPI } from '../hooks/useAPI';

// Register Chart.js components
ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
  TimeScale
);

interface Props {
  sessionId: string | null;
}

const ChartsPanel: React.FC<Props> = ({ sessionId }) => {
  const [tabValue, setTabValue] = useState(0);
  const [timeSeriesData, setTimeSeriesData] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>('');

  const { getTimeSeries } = useAPI();

  const fetchData = useCallback(async () => {
    if (!sessionId) return;

    try {
      setLoading(true);
      const result = await getTimeSeries({
        session_id: sessionId,
        limit: 200,
        fields: 'energy,temperature,quality'
      });
      setTimeSeriesData(result.data || []);
      setError('');
    } catch (err) {
      setError('Failed to fetch time series data');
    } finally {
      setLoading(false);
    }
  }, [sessionId, getTimeSeries]);

  useEffect(() => {
    if (sessionId) {
      fetchData();
      const interval = setInterval(fetchData, 5000); // Update every 5 seconds
      return () => clearInterval(interval);
    }
  }, [sessionId, fetchData]);

  const createChartData = (field: string, label: string, color: string) => {
    const data = timeSeriesData.map(point => ({
      x: new Date(point.timestamp),
      y: point[field]
    }));

    return {
      datasets: [
        {
          label,
          data,
          borderColor: color,
          backgroundColor: color + '20',
          borderWidth: 2,
          fill: false,
          tension: 0.1
        }
      ]
    };
  };

  const chartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        position: 'top' as const,
      },
    },
    scales: {
      x: {
        type: 'time' as const,
        time: {
          displayFormats: {
            minute: 'HH:mm',
            hour: 'HH:mm'
          }
        }
      },
      y: {
        beginAtZero: false
      }
    }
  };

  const charts = [
    {
      title: 'Energy Consumption',
      data: createChartData('energy', 'Energy (kWh/ton)', '#1976d2'),
      description: 'Real-time energy consumption monitoring'
    },
    {
      title: 'Temperature Profile',
      data: createChartData('temperature', 'Temperature (°C)', '#d32f2f'),
      description: 'Kiln temperature over time'
    },
    {
      title: 'Quality Index',
      data: createChartData('quality', 'Quality Index', '#388e3c'),
      description: 'Clinker quality measurements'
    }
  ];

  if (!sessionId) {
    return (
      <Card>
        <CardContent>
          <Typography variant="h6" gutterBottom>
            Real-time Charts
          </Typography>
          <Alert severity="info">
            Start a simulation to view real-time charts
          </Alert>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardContent>
        <Typography variant="h6" gutterBottom>
          Real-time Charts
        </Typography>

        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}

        <Tabs value={tabValue} onChange={(_, newValue) => setTabValue(newValue)}>
          {charts.map((chart, index) => (
            <Tab key={index} label={chart.title} />
          ))}
        </Tabs>

        <Box sx={{ mt: 2, height: 400 }}>
          {charts.map((chart, index) => (
            <Box
              key={index}
              sx={{
                display: tabValue === index ? 'block' : 'none',
                height: '100%'
              }}
            >
              <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                {chart.description}
              </Typography>
              
              {timeSeriesData.length > 0 ? (
                <Line data={chart.data} options={chartOptions} />
              ) : (
                <Alert severity="info">
                  {loading ? 'Loading data...' : 'No data available yet'}
                </Alert>
              )}
            </Box>
          ))}
        </Box>
      </CardContent>
    </Card>
  );
};

export default ChartsPanel;