const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export interface HealthStatus {
  database: string;
  active_database_id?: string;
  table_count?: number;
  baseline_model: {
    available: boolean;
    engine: string;
    url: string;
    model: string;
    installed_models?: string[];
    message: string;
  };
  baseline_model_id: string;
  inference_engine: string;
}

export interface ColumnInfo {
  name: string;
  type: string;
  not_null: boolean;
  primary_key: boolean;
  default: string | null;
}

export interface ForeignKeyInfo {
  column: string;
  referenced_table: string;
  referenced_column: string;
}

export interface TableInfo {
  name: string;
  columns: ColumnInfo[];
  foreign_keys: ForeignKeyInfo[];
}

export interface DatabaseSchema {
  dialect: string;
  active_database_id?: string;
  tables: TableInfo[];
}

export interface DatabaseEntry {
  id: string;
  name: string;
  path: string;
  source: string;
  active?: boolean;
}

export interface ExecutionResult {
  columns: string[];
  rows: Record<string, unknown>[];
  row_count?: number;
  truncated?: boolean;
  error?: string;
}

export interface VerifierResult {
  valid: boolean;
  issues: string[];
  context_issues?: string[];
  abstained: boolean;
  referenced_tables?: string[];
  execution?: ExecutionResult | null;
}

export interface ComparisonResult {
  execution_correct: boolean | null;
  match_detail: string;
  reference_execution: ExecutionResult | null;
}

export interface GenerateResponse {
  prompt: string;
  raw_response: string;
  schema_link: string;
  sql: string;
  format_error?: string;
  model: string;
  tier: string;
  relevant_tables?: string[];
  supplied_schema: string;
  distractors: string[];
  removed_field: string | null;
  reference_sql?: string | null;
  verifier: VerifierResult;
  comparison?: ComparisonResult | null;
  error?: string;
}

export interface DemoQuery {
  id: string;
  question: string;
  reference_sql: string;
  relevant_tables: string[];
  default_tier: string;
  remove_field: string | null;
  unanswerable: boolean;
}

export interface BirdStatus {
  available: boolean;
  root?: string;
  message?: string;
  metadata_files?: string[];
  database_files?: string[];
  error?: string;
}

export interface BirdSample {
  question_id: number | string | null;
  db_id: string;
  question: string;
  evidence?: string | null;
  sql: string;
}

export interface BirdSamplesResponse {
  count?: number;
  samples?: BirdSample[];
  error?: string;
}

export interface BirdInferenceResponse {
  prompt: string;
  raw_response: string;
  schema_link: string;
  sql: string;
  format_error?: string;
  model: string;
  db_id: string;
  tier: string;
  database_path: string;
  relevant_tables: string[];
  distractors: string[];
  removed_field: string | null;
  supplied_schema: string;
  reference_sql?: string | null;
  verifier: VerifierResult;
  comparison?: ComparisonResult | null;
  error?: string;
}

export interface TierMetrics {
  count: number;
  execution_accuracy: number;
  schema_hallucination_rate: number;
  distractor_leakage_rate: number;
  abstention_rate: number;
  format_error_rate: number;
}

export interface BenchmarkMetrics {
  example_count: number;
  execution_accuracy: number;
  answerable_execution_accuracy?: number;
  t3_abstention_accuracy?: number | null;
  schema_hallucination_rate: number;
  distractor_leakage_rate?: number;
  abstention_count?: number;
  format_error_rate?: number;
  t0_to_t2_accuracy_drop?: number | null;
  per_tier?: Record<string, TierMetrics>;
  failure_breakdown?: Record<string, number>;
}

export interface PredictionRecord {
  example_id: string;
  question_group?: string | null;
  db_id?: string | null;
  tier: string;
  question: string;
  evidence?: string | null;
  supplied_schema: string;
  distractor_tables?: string[];
  removed_field?: string | null;
  unanswerable?: boolean;
  prompt: string;
  raw_response: string;
  schema_link: string;
  sql: string;
  format_error?: string;
  reference_sql: string;
  verifier: VerifierResult;
  reference_execution?: ExecutionResult | null;
  execution_correct: boolean | null;
  match_detail?: string | null;
  failure_category: string;
  distractor_leakage?: boolean;
  leaked_distractors?: string[];
  latency_ms?: number | null;
}

export interface BenchmarkRun {
  run_id: number;
  model_name?: string;
  run_type?: string;
  created_at?: string;
  dataset_id?: string;
  config?: Record<string, unknown>;
  metrics: BenchmarkMetrics;
  predictions: PredictionRecord[];
}

export interface BenchmarkRunSummary {
  run_id: number;
  model_name: string;
  run_type: string;
  created_at: string;
  dataset_id: string;
  config: Record<string, unknown>;
  metrics: BenchmarkMetrics;
}

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`Request failed: ${response.status}`);
  return response.json();
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : "{}",
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed: ${response.status}`);
  }
  return response.json();
}
