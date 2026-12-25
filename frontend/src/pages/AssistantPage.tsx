import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { HubScope } from '../api'
import { PageHeading } from '../components/PageHeading'
import { StatusBadge } from '../components/StatusBadge'

export default function AssistantPage({ hub }: { hub: HubScope }) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Awaited<ReturnType<typeof api.chat>> | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!question.trim() || busy) return
    setBusy(true)
    setError('')
    setAnswer(null)
    try {
      setAnswer(await api.chat(question.trim(), hub))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The assistant could not answer right now.')
    } finally {
      setBusy(false)
    }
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
          <StatusBadge>Single-turn</StatusBadge>
          <button
            className="button button-outline"
            onClick={() => { setAnswer(null); setQuestion(''); setError('') }}
          >
            ＋ New question
          </button>
        </div>
      </PageHeading>
      <div className="assistant-body">
        {question && <div className="question-bubble">{question}</div>}
        {busy && (
          <div className="answer-card" aria-live="polite">
            <div className="assistant-name">ScholarVault Assistant</div>
            <p>Searching indexed documents and preparing an answer…</p>
          </div>
        )}
        {answer && (
          <article className="answer-card">
            <div className="assistant-name"><span className="assistant-mark">✦</span>ScholarVault Assistant</div>
            <p className="answer-text">{answer.answer}</p>
            <div className="source-list">
              <strong>Sources</strong>
              {answer.sources.length
                ? answer.sources.map((source) => (
                    <span className="source-pill" key={source.source_id}>
                      <span aria-hidden="true">▤</span>{source.filename} · chunk {source.chunk_index + 1}
                    </span>
                  ))
                : <span className="muted">No matching indexed sources.</span>}
              <span className="response-time">{answer.response_time_ms} ms</span>
            </div>
          </article>
        )}
        {error && <div className="inline-error" role="alert">{error}</div>}
        {!answer && !busy && !question && (
          <div className="assistant-empty">
            <span className="assistant-mark">✦</span>
            <h2>What would you like to know?</h2>
            <p>{hub === 'personal'
              ? 'Answers are grounded only in your indexed study files and include source references.'
              : 'Answers are grounded only in indexed university documents and include source references.'}</p>
          </div>
        )}
      </div>
      <form className="question-form" onSubmit={submit}>
        <label className="visually-hidden" htmlFor="question">Ask a question</label>
        <input
          id="question"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={hub === 'personal'
            ? 'Ask a question about your study files…'
            : 'Ask a question about university materials…'}
          maxLength={2000}
          required
        />
        <button className="button button-primary" type="submit" disabled={busy || !question.trim()}>
          {busy ? 'Thinking…' : 'Ask  ▷'}
        </button>
      </form>
    </section>
  )
}
