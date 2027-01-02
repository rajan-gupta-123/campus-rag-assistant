import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { HubScope, Source } from '../api'
import {
  getChatStorageKey,
  hasAnsweredTurn,
  hasFeedbackBeenAsked,
  loadChatHistory,
  markFeedbackAsked,
  saveChatHistory,
} from '../chatSession'
import type { ChatTurn } from '../chatSession'
import { FeedbackModal } from '../components/FeedbackModal'
import { PageHeading } from '../components/PageHeading'
import { StatusBadge } from '../components/StatusBadge'

const STARTER_PROMPTS: Record<HubScope, string[]> = {
  personal: [
    'Summarize the key points from my uploaded notes',
    'List the important dates or deadlines mentioned in my files',
    'What topics are covered in my study documents?',
  ],
  university: [
    'What are the key academic rules or policies?',
    'Summarize the latest university notice or guidelines',
    'Are there any exam or submission deadlines mentioned?',
  ],
}

function getGreeting(userName: string): string {
  const hour = new Date().getHours()
  const timeGreeting = hour >= 5 && hour < 12
    ? 'Good morning'
    : hour >= 12 && hour < 17
      ? 'Good afternoon'
      : 'Good evening'
  const firstName = userName.trim().split(/\s+/)[0]
  return firstName
    ? `Hello ${firstName}, ${timeGreeting}! How may I help you today?`
    : `Hello, ${timeGreeting}! How may I help you today?`
}

function formatTime(timestamp?: number): string {
  if (!timestamp) return ''
  return new Date(timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

function renderFormattedText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={index}>{part.slice(2, -2)}</strong>
    }
    return part
  })
}

function formatReferences(sources?: Source[]): string {
  if (!sources?.length) return ''
  return sources
    .map((source) => `${source.filename} · chunk ${source.chunk_index + 1}`)
    .join(', ')
}

export default function AssistantPage({
  hub,
  userId,
  userName,
}: {
  hub: HubScope
  userId: string
  userName: string
}) {
  const storageKey = getChatStorageKey(userId, hub)
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState<ChatTurn[]>(() => loadChatHistory(storageKey))
  const [busy, setBusy] = useState(false)
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [showScrollButton, setShowScrollButton] = useState(false)
  const [feedbackOpen, setFeedbackOpen] = useState(false)
  const [feedbackNotice, setFeedbackNotice] = useState('')
  const scrollContainerRef = useRef<HTMLDivElement | null>(null)
  const endRef = useRef<HTMLDivElement | null>(null)
  const inputRef = useRef<HTMLInputElement | null>(null)
  const activeKeyRef = useRef(storageKey)
  const copiedTimerRef = useRef<number | null>(null)
  const noticeTimerRef = useRef<number | null>(null)

  useEffect(() => {
    activeKeyRef.current = storageKey
    inputRef.current?.focus()
    return () => {
      if (copiedTimerRef.current !== null) {
        window.clearTimeout(copiedTimerRef.current)
      }
      if (noticeTimerRef.current !== null) {
        window.clearTimeout(noticeTimerRef.current)
      }
    }
  }, [storageKey])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns.length, busy])

  const onBodyScroll = () => {
    const container = scrollContainerRef.current
    if (!container) return
    const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight
    setShowScrollButton(distanceFromBottom > 120)
  }

  const scrollToBottom = () => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }

  const sendQuestion = async (rawQuestion: string) => {
    const trimmed = rawQuestion.trim()
    if (!trimmed || busy) return

    const turnId = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    const requestKey = storageKey
    const pendingTurn: ChatTurn = { id: turnId, question: trimmed, createdAt: Date.now() }

    setQuestion('')
    setBusy(true)
    setTurns((previous) => {
      const next = [...previous, pendingTurn]
      saveChatHistory(requestKey, next)
      return next
    })

    try {
      const result = await api.chat(trimmed, hub)
      if (activeKeyRef.current !== requestKey) return
      setTurns((previous) => {
        const next = previous.map((turn) =>
          turn.id === turnId
            ? {
                ...turn,
                answer: result.answer,
                sources: result.sources,
                responseTimeMs: result.response_time_ms,
              }
            : turn,
        )
        saveChatHistory(requestKey, next)
        return next
      })
    } catch (reason) {
      if (activeKeyRef.current !== requestKey) return
      const message = reason instanceof Error
        ? reason.message
        : 'The assistant could not answer right now.'
      setTurns((previous) => {
        const next = previous.map((turn) =>
          turn.id === turnId ? { ...turn, error: message } : turn,
        )
        saveChatHistory(requestKey, next)
        return next
      })
    } finally {
      if (activeKeyRef.current === requestKey) {
        setBusy(false)
        inputRef.current?.focus()
      }
    }
  }

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    void sendQuestion(question)
  }

  const copyAnswer = async (turnId: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedId(turnId)
      if (copiedTimerRef.current !== null) {
        window.clearTimeout(copiedTimerRef.current)
      }
      copiedTimerRef.current = window.setTimeout(() => setCopiedId(null), 1500)
    } catch {
      // Ignore clipboard errors in unsupported contexts.
    }
  }

  const performClearChat = (notice?: string) => {
    setTurns([])
    setQuestion('')
    setCopiedId(null)
    setShowScrollButton(false)
    setFeedbackOpen(false)
    saveChatHistory(storageKey, [])
    markFeedbackAsked(userId, hub, false)
    if (notice) {
      setFeedbackNotice(notice)
      if (noticeTimerRef.current !== null) {
        window.clearTimeout(noticeTimerRef.current)
      }
      noticeTimerRef.current = window.setTimeout(() => setFeedbackNotice(''), 3000)
    }
    inputRef.current?.focus()
  }

  const clearChat = () => {
    if (hasAnsweredTurn(turns) && !hasFeedbackBeenAsked(userId, hub)) {
      setFeedbackOpen(true)
      return
    }
    performClearChat()
  }

  return (
    <section className="assistant-page">
      <PageHeading
        title="AI Assistant"
        description={hub === 'personal'
          ? 'Answers use only files uploaded to your Personal Study Hub.'
          : 'Answers use only documents in the shared University Hub.'}
      >
        <div className="heading-actions">
          <StatusBadge>Session history</StatusBadge>
          <button
            className="button button-outline"
            type="button"
            onClick={clearChat}
            disabled={busy || (!turns.length && !question)}
          >
            ＋ Clear chat
          </button>
        </div>
      </PageHeading>
      {feedbackNotice && <p className="inline-success" role="status">{feedbackNotice}</p>}
      <div className="assistant-viewport">
        <div
          className="assistant-body"
          ref={scrollContainerRef}
          onScroll={onBodyScroll}
        >
          {turns.map((turn) => (
            <div className="assistant-turn" key={turn.id}>
              <div className="question-row">
                <div className="question-bubble">{turn.question}</div>
                {turn.createdAt && <time className="message-time">{formatTime(turn.createdAt)}</time>}
              </div>
              {turn.answer !== undefined && (
                <article className="answer-message">
                  <span className="assistant-mark assistant-message-mark" aria-hidden="true">✦</span>
                  <div className="answer-content">
                    <p className="answer-text">{renderFormattedText(turn.answer)}</p>
                    <div className="answer-actions">
                      <button
                        className="copy-button"
                        type="button"
                        onClick={() => void copyAnswer(turn.id, turn.answer ?? '')}
                        aria-label="Copy answer"
                      >
                        {copiedId === turn.id ? 'Copied' : 'Copy'}
                      </button>
                      {turn.sources?.length ? (
                        <span className="source-tooltip-wrap" tabIndex={0} aria-label={`Sources: ${formatReferences(turn.sources)}`}>
                          <span className="source-icon-button" aria-hidden="true">i</span>
                          <span className="source-tooltip" role="tooltip">
                            {turn.sources.map((source) => (
                              <span className="source-tooltip-line" key={source.source_id}>
                                {source.filename} · chunk {source.chunk_index + 1}
                              </span>
                            ))}
                          </span>
                        </span>
                      ) : null}
                    </div>
                  </div>
                </article>
              )}
              {turn.error && <div className="inline-error" role="alert">{turn.error}</div>}
            </div>
          ))}
          {busy && (
            <div className="answer-message" aria-live="polite">
              <span className="assistant-mark assistant-message-mark" aria-hidden="true">✦</span>
              <p className="typing-status">
                <span>Looking that up for you</span>
                <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>
              </p>
            </div>
          )}
          {!turns.length && !busy && (
            <div className="assistant-empty">
              <span className="assistant-mark">✦</span>
              <h2>{getGreeting(userName)}</h2>
              <p>{hub === 'personal'
                ? 'Answers are grounded only in your indexed study files and include source references.'
                : 'Answers are grounded only in indexed university documents and include source references.'}</p>
              <div className="starter-prompts" aria-label="Suggested prompts">
                {STARTER_PROMPTS[hub].map((prompt) => (
                  <button
                    className="starter-chip"
                    type="button"
                    key={prompt}
                    onClick={() => void sendQuestion(prompt)}
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>
        {showScrollButton && (
          <button
            className="scroll-latest-button"
            type="button"
            onClick={scrollToBottom}
            aria-label="Jump to latest message"
          >
            ↓ Latest
          </button>
        )}
      </div>
      <form className="question-form" onSubmit={submit}>
        <label className="visually-hidden" htmlFor="question">Ask a question</label>
        <input
          ref={inputRef}
          id="question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={hub === 'personal'
            ? 'Ask a question about your study files…'
            : 'Ask a question about university materials…'}
          maxLength={2000}
          autoComplete="off"
          required
        />
        <button className="button button-primary" type="submit" disabled={busy || !question.trim()}>
          {busy ? 'Thinking…' : 'Ask  ▷'}
        </button>
      </form>
      <p className="composer-hint">Answers are grounded strictly in indexed documents · Press Enter to send</p>
      {feedbackOpen && (
        <FeedbackModal
          hub={hub}
          trigger="clear_chat"
          turns={turns}
          onClose={() => setFeedbackOpen(false)}
          onSkip={() => {
            markFeedbackAsked(userId, hub, true)
            performClearChat()
          }}
          onSubmitted={() => {
            markFeedbackAsked(userId, hub, true)
            performClearChat('Thanks for your feedback!')
          }}
        />
      )}
    </section>
  )
}
