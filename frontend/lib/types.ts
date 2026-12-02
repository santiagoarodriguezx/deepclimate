export type Station = {
  id: string;
  source_id?: string | null;
  name: string;
  code?: string | null;
  municipality?: string | null;
  latitude: number | null;
  longitude: number | null;
  altitude?: number | null;
  station_type: string;
  active: boolean;
  neighborhood?: string | null;
  subbasin?: string | null;
};

export type Observation = {
  station_id: string;
  station_name?: string;
  station_code?: string;
  municipality?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  station_type?: string;
  variable_id: string;
  value: number;
  unit: string;
  observed_at: string;
  quality_status: string;
};

export type SeriesPoint = {
  timestamp: string;
  value: number;
  min?: number;
  max?: number;
  count?: number;
  quality_status?: string;
};

export type TimeSeries = {
  station_id: string;
  variable_id: string;
  days: number;
  aggregation: string;
  points_count: number;
  series: SeriesPoint[];
};

export type EnvironmentalEvent = {
  id?: number;
  event_type: string;
  severity: string;
  title: string;
  description: string;
  detected_at: string;
  station_ids: string[];
  evidence?: Record<string, unknown>;
};

export type Freshness = {
  variable_id: string;
  checked_at: string;
  total_stations: number;
  stations_online: number;
  stations_offline: number;
  average_lag_seconds: number | null;
  status_distribution: Record<string, number>;
  stations: Array<{ station_id: string; station_name: string; status: string; lag_seconds: number | null }>;
};

export type ModelRun = {
  id: number;
  model_name: string;
  model_version?: string | null;
  station_id: string;
  variable_id: string;
  horizon_hours: number | null;
  trained_at: string;
  training_points: number;
  validation_points: number;
  training_window_hours?: number | null;
  features?: string[];
  validation_method?: string | null;
  train_start: string;
  train_end: string;
  metrics: Record<string, number | number[] | null>;
};

export type Forecast = {
  status: string;
  reason?: string;
  station_id?: string;
  variable_id?: string;
  model?: string;
  model_run_id?: number;
  trained_at?: string;
  generated_at?: string;
  horizon_hours?: number;
  uncertainty_status?: string;
  experimental?: boolean;
  metrics?: Record<string, number | null>;
  forecast: Array<{ timestamp: string; prediction: number }>;
};

export type ForecastRun = {
  id: number;
  station_id: string;
  variable_id: string;
  horizon_hours: 24 | 48 | 72;
  model_run_id: number | null;
  generated_at: string;
  status: string;
  reason: string | null;
  metrics: Record<string, number | null>;
  forecast: Array<{ timestamp: string; prediction: number }>;
  experimental: boolean;
  uncertainty_status: string;
};

export type TrainingEligibility = {
  station_id: string;
  variable_id: string;
  horizon_hours: number;
  status: string;
  reason: string;
  available_observations: number;
  required_observations: number;
  temporal_coverage_hours: number;
  observed_time_span_hours: number;
  last_valid_observation: string | null;
  invalid_timestamp_count: number;
  missing_variables: string[];
  next_evaluation: string;
};

export type ShortTermForecast = {
  id: number;
  station_id: string;
  station_name?: string | null;
  municipality?: string | null;
  variable_id: string;
  horizon_minutes: 15 | 30 | 60 | 180 | 360 | 720 | 1440;
  generated_at: string;
  valid_at: string | null;
  source_observation_at: string | null;
  status: string;
  model_name: string;
  model_version: string;
  prediction: number | null;
  persistence_prediction: number | null;
  lower: number | null;
  upper: number | null;
  quality_score: number | null;
  metrics: Record<string, unknown>;
  reason: string | null;
  unit: string;
  source_id: string;
  record_type: "experimental_forecast";
};

export type ExecutiveSignal = {
  id: string;
  kind: string;
  title: string;
  detail: string;
  source_id: string | null;
  station_count?: number;
  direction?: string;
  severity?: string;
};

export type ExecutiveForecastWindow = {
  hours: 3 | 6 | 12 | 24;
  rain_probability_max_pct: number | null;
  rain_total_mm: number | null;
  rain_points: number;
  rain_expected_points: number;
  temperature_min_c: number | null;
  temperature_max_c: number | null;
  rain_source_id: string | null;
  amount_source_id: string | null;
  temperature_source_id: string | null;
};

export type ExecutiveBrief = {
  generated_at: string;
  method: string;
  headline: string;
  summary: string;
  signals: ExecutiveSignal[];
  forecast_windows: ExecutiveForecastWindow[];
  pm25_trend: {
    direction: "increasing" | "decreasing" | "stable";
    previous_median: number;
    recent_median: number;
    change: number;
    points: number;
    source_id: string;
    source_name: string;
    unit: string;
  } | null;
  coverage: {
    variable_id: string;
    stations_with_recent_valid_observation: number;
    stations_in_freshness_inventory: number;
    coverage_pct: number | null;
    quality: "good" | "partial" | "insufficient";
  };
  interpretation_limits: string[];
};

export type AgentAnswer = {
  query: string;
  answer: string;
  evidence: {
    stations: string[];
    variables: string[];
    ml_models_applied: string[];
    data_freshness: string;
    active_anomalies_count: number;
    tool_calls_executed: number;
    execution_time_ms: number;
  };
  steps?: Array<{
    step: number;
    tool: string;
    status: string;
    latency_ms: number;
    error_code?: string;
  }>;
  ai_provider?: string;
  ai_model?: string | null;
};

export type Health = {
  status: string;
  platform: string;
  active_stations: number;
  data_freshness: { stations_online: number; average_lag_seconds: number | null };
};

export type DashboardSnapshot = {
  generated_at: string;
  refresh_after_seconds: number;
  stations: Station[];
  station_counts: Record<string, number>;
  observations: Record<string, Observation[]>;
  regional_forecasts: Record<string, RegionalForecast>;
  regional_history: Record<string, RegionalHistory>;
  network_history: Record<string, RegionalHistory>;
  model_forecasts: ForecastRun[];
  short_term_forecasts: ShortTermForecast[];
  models: ModelRun[];
  events: EnvironmentalEvent[];
  freshness: Freshness;
  sources: SourceCatalog;
  pipeline_runs: SourceRun[];
  executive_brief: ExecutiveBrief;
};

export type SourceRun = {
  id: number;
  source_id: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  records_count: number;
  latency_ms: number | null;
  error_message: string | null;
  metadata: Record<string, unknown>;
};

export type Source = {
  id: string;
  name: string;
  category: string;
  url: string;
  variables: string[];
  temporal_resolution: string;
  spatial_resolution: string;
  update_frequency: string;
  latency: string;
  license: string;
  integration: string;
  status: string;
  enabled?: boolean;
  limitation?: string;
  last_run: SourceRun | null;
  availability_scan?: SourceRun | null;
  model_states?: {
    available: boolean;
    configured: boolean;
    executable_for_aburra_inputs: boolean;
    executed: boolean;
    validated_for_aburra: boolean;
  };
  records_stored: number;
  latest_valid_time: string | null;
};

export type SourceCatalog = {
  checked_at: string;
  sources: Source[];
  decision_provider: { provider: string; status: string; reason: string; fallback: string };
};

export type SchedulerWorker = {
  source_id: string;
  interval_seconds: number;
  active_lease: boolean;
  lease: { owner_id: string; locked_until: string | null; updated_at: string | null } | null;
  last_run: SourceRun | null;
  last_successful_run: SourceRun | null;
  process: {
    status: string;
    failures: number;
    runs: number;
    last_status: string | null;
    last_error: string | null;
    next_due_at: string | null;
  } | null;
};

export type SchedulerStatus = {
  generated_at: string;
  process_owner: string;
  embedded_workers: boolean;
  workers: SchedulerWorker[];
};

export type JevDecision = {
  id: number;
  action: string;
  subject: string;
  allowed: boolean;
  reason: string;
  engine: string;
  external_provider_status: string;
  created_at: string;
  metadata: Record<string, unknown>;
};

export type RegionalForecast = {
  status: string;
  reason?: string;
  source_id?: string;
  source_name?: string;
  variable_id?: string;
  unit?: string;
  latitude?: number;
  longitude?: number;
  spatial_resolution?: string;
  temporal_resolution?: string;
  generated_at?: string | null;
  forecast: Array<{ timestamp: string; value: number }>;
};

export type RegionalHistory = {
  status: string;
  reason?: string;
  source_id?: string;
  source_name?: string;
  variable_id?: string;
  unit?: string;
  spatial_resolution?: string;
  temporal_resolution?: string;
  latest_fetch_at?: string;
  series: Array<{ timestamp: string; value: number; count?: number }>;
};

export type GibsLayer = {
  id: string;
  title: string;
  default_time: string;
  time_ranges: string[];
  tile_matrix_set: string;
  max_zoom: number | null;
  formats: string[];
  legend_url?: string | null;
  variable?: string;
  product?: string;
  measurement_type?: "satellite_estimate" | "satellite_imagery";
  unit?: string;
  spatial_resolution?: string;
  temporal_resolution?: string;
  description?: string;
};

export type GibsLayers = {
  provider: string;
  checked_at: string;
  layers: GibsLayer[];
  missing_layers?: string[];
  interpretation: string;
};

export const VARIABLES = [
  { id: "PM25", label: "PM2.5", unit: "µg/m³", category: "air_quality" },
  { id: "PM10", label: "PM10", unit: "µg/m³", category: "air_quality" },
  { id: "O3", label: "Ozono", unit: "µg/m³", category: "air_quality" },
  { id: "temperature", label: "Temperatura", unit: "°C", category: "meteorology" },
  { id: "humidity", label: "Humedad", unit: "%", category: "meteorology" },
  { id: "rain", label: "Precipitación", unit: "mm · intervalo no publicado", category: "hydrology" },
  { id: "river_level", label: "Nivel", unit: "unidad no validada", category: "hydrology" },
] as const;

export const variableMeta = (id: string) => VARIABLES.find((item) => item.id === id) ?? {
  id, label: id, unit: "", category: "other",
};

export type SpatialAnomaly = {
  station_id: string;
  station_name: string;
  municipality: string;
  value: number;
  neighbor_mean: number;
  neighbor_std: number;
  local_deviation_score: number;
  difference: number;
  direction: "higher_than_neighbors" | "lower_than_neighbors";
  neighbor_count: number;
  closest_neighbors: Array<{ station_id: string; station_name: string; distance_km: number; value: number }>;
};

export type SpatialAnomaliesResponse = {
  variable_id: string;
  stations_evaluated: number;
  status: "available" | "insufficient_data";
  spatial_anomalies_count: number;
  anomalies: SpatialAnomaly[];
};

export type TemporalAnomaly = {
  timestamp: string;
  value: number;
  expected_range: [number, number];
  score: number;
  method: string;
  direction: "high" | "low";
};

export type TemporalAnomaliesResponse = {
  station_id: string;
  variable_id: string;
  period_days: number;
  points_evaluated: number;
  status: "available" | "insufficient_data" | "station_not_found";
  anomalies_detected_count: number;
  anomalies: TemporalAnomaly[];
};

export type ClusterStation = {
  station_id: string;
  station_name: string;
  municipality: string | null;
  pm25: number;
  current_pm25?: number;
  mean_pm25?: number;
  std_pm25?: number;
  p95_pm25?: number;
  morning_mean_pm25?: number;
  evening_mean_pm25?: number;
  altitude_m?: number;
  hourly_points?: number;
};

export type ClusterGroup = {
  cluster_id: number;
  label: string;
  description: string;
  station_count: number;
  avg_pm25: number;
  feature_means: Record<string, number>;
  stations: ClusterStation[];
};

export type ClusterDiagnostics = {
  candidate_stations: number;
  eligible_stations: number;
  requested_clusters: number;
  feature_pipeline: string;
  features_used?: string[];
  features_omitted?: string[];
  unique_feature_rows?: number;
  effective_clusters?: number;
  imputed_values?: number;
  silhouette_score?: number | null;
  inertia?: number;
  validation_note?: string;
  missing_columns?: string[];
};

export type ClustersResponse = {
  status: "available" | "insufficient_data";
  reason?: string;
  n_clusters: number;
  clusters: ClusterGroup[];
  diagnostics?: ClusterDiagnostics;
  data_diagnostics?: {
    window_days: number;
    minimum_hourly_points: number;
    active_stations: number;
    stations_with_observations: number;
    eligible_stations: number;
    excluded_stations: Array<{ station_id: string; reason: string; hourly_points: number }>;
    temporal_resolution: string;
    quality_filter: string;
  };
};

export type AutomaticForecasts = {
  count: number;
  generated_at: string | null;
  forecasts: ForecastRun[];
};

