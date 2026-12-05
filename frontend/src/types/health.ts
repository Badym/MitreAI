export interface HealthResponse {
  status: 'ok' | 'error'
  database: 'ok' | 'unavailable'
  rag?: 'ok' | 'unavailable' | 'mock'
}
