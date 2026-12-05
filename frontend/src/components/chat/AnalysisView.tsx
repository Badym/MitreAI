import type { Analysis, AnalyzedTechnique, QueryInfo } from '../../types/analysis'
import { StatusBadge } from '../ui/StatusBadge'
import styles from './AnalysisView.module.css'

interface AnalysisViewProps {
  analysis: Analysis
}

// Odpowiedź serwisu RAG: ocena modelu, rozpoznane urządzenia i karty technik ATT&CK.
// Nazwy, taktyki, linki i mitygacje pochodzą z bazy MITRE; od modelu tylko ocena i uzasadnienia.
export function AnalysisView({ analysis }: AnalysisViewProps) {
  const { llm, techniques, assets, query } = analysis

  return (
    <div className={styles.analysis}>
      {query && <QueryNote query={query} />}
      {llm.summary && <p className={styles.summary}>{llm.summary}</p>}
      {llm.message && (
        <StatusBadge tone={llm.status === 'error' ? 'warning' : 'neutral'}>{llm.message}</StatusBadge>
      )}

      {assets.length > 0 && (
        <p className={styles.assets}>
          Rozpoznane typy urządzeń:{' '}
          {assets.map((asset, index) => (
            <span key={asset.id}>
              {index > 0 && ', '}
              <a href={asset.url} target="_blank" rel="noreferrer">
                {asset.name}
              </a>
            </span>
          ))}
        </p>
      )}

      {techniques.length === 0 ? (
        <p className={styles.empty}>Nie znaleziono technik pasujących do opisu.</p>
      ) : (
        <ol className={styles.cards}>
          {techniques.map((technique) => (
            <li key={technique.id}>
              <TechniqueCard technique={technique} />
            </li>
          ))}
        </ol>
      )}

      <p className={styles.footer}>
        MITRE ATT&amp;CK for ICS {analysis.attack_version}
        {llm.status === 'ok' && llm.model ? ` · wybór i uzasadnienia: ${llm.model}` : ' · wyniki wyszukiwania'}
        {' · sugestie wymagają weryfikacji analityka'}
      </p>
    </div>
  )
}

const INPUT_TYPE_LABELS: Record<QueryInfo['input_type'], string> = {
  component: 'opis urządzenia',
  threat: 'możliwy atak',
  incident: 'incydent',
}

// Krok 1: jak model zrozumiał opis i jakimi zapytaniami dodatkowo szukano.
function QueryNote({ query }: { query: QueryInfo }) {
  return (
    <details className={styles.query}>
      <summary>
        <span className={styles.label}>Jak zrozumiano opis ({INPUT_TYPE_LABELS[query.input_type]}):</span>{' '}
        {query.interpretation}
      </summary>
      <ul>
        {query.queries.map((text, index) => (
          <li key={`${index}-${text}`}>{text}</li>
        ))}
      </ul>
    </details>
  )
}

function TechniqueCard({ technique }: { technique: AnalyzedTechnique }) {
  const detections = technique.detections ?? []
  const hasMitigationDetails = technique.mitigations.some(
    (mitigation) => Boolean(mitigation.how) || (mitigation.standards?.length ?? 0) > 0,
  )

  return (
    <article className={styles.card}>
      <header className={styles.cardHeader}>
        <a className={styles.title} href={technique.url} target="_blank" rel="noreferrer">
          <span className={styles.id}>{technique.id}</span> {technique.name}
        </a>
        <ul className={styles.tactics} aria-label="Taktyki">
          {technique.tactics.map((tactic) => (
            <li key={tactic.id}>{tactic.name}</li>
          ))}
        </ul>
      </header>

      {technique.reason && <p className={styles.reason}>{technique.reason}</p>}

      {detections.length > 0 && (
        <p className={styles.detections}>
          <span className={styles.label}>Wykrywanie:</span>{' '}
          {detections.map((detection, index) => (
            <span key={detection.id}>
              {index > 0 && ', '}
              {detection.url ? (
                <a href={detection.url} target="_blank" rel="noreferrer">
                  {detection.name}
                </a>
              ) : (
                detection.name
              )}
            </span>
          ))}
        </p>
      )}

      {technique.mitigations.length > 0 &&
        (hasMitigationDetails ? (
          <details className={styles.mitigationsDetails}>
            <summary>
              <span className={styles.label}>Mitygacje ({technique.mitigations.length}):</span>{' '}
              {technique.mitigations.map((mitigation) => mitigation.name).join(', ')}
            </summary>
            <ul className={styles.mitigationList}>
              {technique.mitigations.map((mitigation) => (
                <li key={mitigation.id}>
                  {mitigation.url ? (
                    <a href={mitigation.url} target="_blank" rel="noreferrer">
                      <span className={styles.id}>{mitigation.id}</span> {mitigation.name}
                    </a>
                  ) : (
                    <span>
                      <span className={styles.id}>{mitigation.id}</span> {mitigation.name}
                    </span>
                  )}
                  {mitigation.how && <p className={styles.mitigationHow}>{mitigation.how}</p>}
                  {mitigation.standards && mitigation.standards.length > 0 && (
                    <p className={styles.standards}>Standardy: {mitigation.standards.join('; ')}</p>
                  )}
                </li>
              ))}
            </ul>
          </details>
        ) : (
          <p className={styles.mitigations}>
            <span className={styles.label}>Mitygacje:</span>{' '}
            {technique.mitigations.map((mitigation) => mitigation.name).join(', ')}
          </p>
        ))}
    </article>
  )
}
