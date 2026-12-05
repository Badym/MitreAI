import { asAnalysis } from '../../types/analysis'
import type { MessageRole } from '../../types/chat'
import { AnalysisView } from './AnalysisView'
import styles from './MessageBubble.module.css'

interface MessageBubbleProps {
  role: MessageRole
  content: string
  analysis?: Record<string, unknown> | null
}

export function MessageBubble({ role, content, analysis }: MessageBubbleProps) {
  // Odpowiedź serwisu RAG rysujemy jako karty technik; zwykły tekst zostaje dla pozostałych.
  const parsed = role === 'assistant' ? asAnalysis(analysis) : null

  return (
    <div className={`${styles.row} ${styles[role]}`}>
      <div className={styles.bubble}>{parsed ? <AnalysisView analysis={parsed} /> : content}</div>
    </div>
  )
}
