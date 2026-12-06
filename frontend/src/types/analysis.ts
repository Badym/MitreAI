// Wynik serwisu RAG (POST /api/analyze w rag/), zapisany przez backend w polu `analysis` wiadomości.

export interface AttackRef {
  id: string
  name: string
}

export interface AnalyzedMitigation extends AttackRef {
  url?: string
  how?: string
  standards?: string[]
}

export interface AnalyzedDetection extends AttackRef {
  url?: string
}

export interface AnalyzedTechnique {
  id: string
  name: string
  url: string
  tactics: AttackRef[]
  score: number
  matched_assets: AttackRef[]
  reason: string | null
  mitigations: AnalyzedMitigation[]
  detections?: AnalyzedDetection[]
}

export interface AssetHit {
  id: string
  name: string
  url: string
  score: number
}

// Krok 1: jak model zrozumiał opis przed wyszukiwaniem (brak, gdy szukano po samym opisie).
export interface QueryInfo {
  interpretation: string
  input_type: 'component' | 'threat' | 'incident'
  assets: string[]
  queries: string[]
}

export type LlmStatus = 'ok' | 'disabled' | 'error'

export interface Analysis {
  input_type: string
  attack_version: string
  language?: string | null
  assets: AssetHit[]
  llm: {
    status: LlmStatus
    model: string | null
    summary: string | null
    message: string | null
  }
  query?: QueryInfo | null
  techniques: AnalyzedTechnique[]
}

// Pole `analysis` ma w API typ „dowolny obiekt”; sprawdzamy kształt, zanim narysujemy karty.
export function asAnalysis(value: unknown): Analysis | null {
  if (typeof value !== 'object' || value === null) {
    return null
  }
  const candidate = value as Partial<Analysis>
  if (
    !Array.isArray(candidate.techniques) ||
    candidate.llm === null ||
    typeof candidate.llm !== 'object'
  ) {
    return null
  }
  return candidate as Analysis
}
