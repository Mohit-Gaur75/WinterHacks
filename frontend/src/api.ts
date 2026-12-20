import type { AlertRecord, DistrictPreset, EvaluationResponse, HourlyPoint, MonitorSummary, Plot } from './types';

const API_BASE = import.meta.env.VITE_API_BASE || '/api';

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  const text = await res.text();
  if (!text) {
    throw new Error('Backend server is not running on port 8000. Start it with: .\\.venv\\Scripts\\python.exe -m backend.local_server');
  }
  const data = JSON.parse(text);
  if (!res.ok) {
    throw new Error(data?.error || `Request failed (${res.status})`);
  }
  return data as T;
}

export async function fetchPresets(): Promise<DistrictPreset[]> {
  const data = await requestJson<{ presets: DistrictPreset[] }>('/presets');
  return data.presets;
}

export async function fetchPlots(): Promise<Plot[]> {
  const data = await requestJson<{ plots: Plot[] }>('/plots');
  return data.plots;
}

export async function createPlot(payload: {
  farmerName: string;
  cropType: string;
  growthStage: string;
  locationName: string;
  lat: number;
  lon: number;
  contact: string;
  language: 'en' | 'hi';
}): Promise<Plot> {
  const data = await requestJson<{ plot: Plot }>('/plots', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  return data.plot;
}

export async function deletePlot(plotId: string): Promise<void> {
  await requestJson(`/plots?plotId=${encodeURIComponent(plotId)}`, {
    method: 'DELETE',
  });
}

export async function runMonitorBatch(simulated = false): Promise<MonitorSummary> {
  return requestJson<MonitorSummary>('/monitor', {
    method: 'POST',
    body: JSON.stringify({ simulated }),
  });
}

export async function fetchForecast(plotId: string): Promise<{
  plot: Plot;
  peak: HourlyPoint;
  timeline: HourlyPoint[];
}> {
  return requestJson(`/forecast?plotId=${encodeURIComponent(plotId)}`);
}

export async function simulateColdWave(plotId: string): Promise<EvaluationResponse> {
  return requestJson<EvaluationResponse>('/simulate', {
    method: 'POST',
    body: JSON.stringify({ plotId, forceAlert: true }),
  });
}

export async function fetchAlerts(plotId?: string): Promise<AlertRecord[]> {
  const q = plotId ? `?plotId=${encodeURIComponent(plotId)}` : '';
  const data = await requestJson<{ alerts: AlertRecord[] }>(`/alerts${q}`);
  return data.alerts;
}
