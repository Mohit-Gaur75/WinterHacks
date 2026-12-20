export type CropType = 'potato' | 'mustard' | 'peas' | 'wheat';
export type Severity = 'LOW' | 'MODERATE' | 'CRITICAL';

export interface DistrictPreset {
  locationName: string;
  lat: number;
  lon: number;
  defaultCrop: CropType;
}

export interface Plot {
  plotId: string;
  farmerName: string;
  cropType: CropType;
  growthStage?: string;
  locationName: string;
  lat: number;
  lon: number;
  contact?: string;
  language?: 'en' | 'hi';
  createdAt?: string;
}

export interface HourlyPoint {
  time: string;
  tempC: number;
  dewPointC: number;
  windKmh: number;
  cloudCoverPct: number;
  riskScore: number;
  severity: Severity;
  frostType: string;
  cropName: string;
  reasons: string[];
  actionsEn: string[];
  actionsHi: string[];
}

export interface AlertRecord {
  plotId: string;
  alertTimestamp: string;
  dateKey: string;
  locationName: string;
  cropType: string;
  riskScore: number;
  severity: Severity;
  frostType: string;
  minTempC: number;
  dewPointC: number;
  windKmh: number;
  actionsEn: string[];
  actionsHi: string[];
  agentSummary?: string;
  simulated?: boolean;
  deliveryStatus?: string;
}

export interface EvaluationResponse {
  plotId: string;
  locationName: string;
  cropType: string;
  simulated: boolean;
  decision: 'ALERT_SENT' | 'SKIPPED_ALREADY_ALERTED' | 'NO_ACTION_NEEDED';
  peak: HourlyPoint;
  timeline: HourlyPoint[];
  agentSummary: string;
  delivery?: { sns?: string; ntfy?: string } | null;
}

export interface MonitorSummary {
  checked: number;
  alertsSent: number;
  skippedDuplicate: number;
  noActionNeeded: number;
  errors: Array<{ plotId?: string; error: string }>;
}

export interface MonitorStatus {
  active: boolean;
  mode: string;
  intervalSeconds?: number;
  lastRunAt: string | null;
  checked: number;
  alertsSent: number;
}
