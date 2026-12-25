import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import { PageHeading } from '../components/PageHeading'
import { StatusBadge } from '../components/StatusBadge'

export default function SupportPage() {
  const [topic, setTopic] = useState('Request a missing company document')
  const [details, setDetails] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setBusy(true)
    setMessage('')
    setError('')
    try {
      const result = await api.submitSupport(topic, details)
      setMessage(`${result.message} Reference: ${result.request_id}`)
      setDetails('')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not submit the request.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeading
        title="Help & Support"
        description="Reach IT or HR support, report missing documents, or browse quick answers."
      />
      <div className="support-grid">
        <article className="panel support-card">
          <div className="support-team">
            <span className="service-icon">▣</span>
            <div><h2>IT &amp; Workspace Support</h2><small>it-help@ScholarVault.internal</small></div>
            <StatusBadge tone="good">Online</StatusBadge>
          </div>
          <p>Login issues, access, or reporting an AI Assistant retrieval error.</p>
          <div className="support-meta"><span>Typical response</span><strong>&lt; 2 hours</strong></div>
        </article>
        <article className="panel support-card">
          <div className="support-team">
            <span className="service-icon">♧</span>
            <div><h2>People &amp; Policy Desk</h2><small>people-ops@ScholarVault.internal</small></div>
            <StatusBadge>Mon–Fri</StatusBadge>
          </div>
          <p>Questions about leave, benefits, onboarding, or handbook updates.</p>
          <div className="support-meta"><span>Hours</span><strong>09:00 – 18:00</strong></div>
        </article>
      </div>
      <section className="panel support-form-panel">
        <h2>Send a support request</h2>
        <p>Need a document added or help from a team member? Submit a note below.</p>
        <form onSubmit={submit}>
          <label htmlFor="support-topic">Topic</label>
          <select id="support-topic" value={topic} onChange={(event) => setTopic(event.target.value)}>
            <option>Request a missing company document</option>
            <option>Report an AI Assistant answer</option>
            <option>Login or access issue</option>
            <option>Other help</option>
          </select>
          <label htmlFor="support-details">Details</label>
          <textarea
            id="support-details"
            value={details}
            onChange={(event) => setDetails(event.target.value)}
            placeholder="Describe what you were looking for or how we can help…"
            minLength={1}
            maxLength={4000}
            required
          />
          <div className="form-actions">
            {error && <span className="form-error" role="alert">{error}</span>}
            {message && <span className="inline-success" role="status">{message}</span>}
            <button className="button button-primary" disabled={busy}>
              {busy ? 'Submitting…' : 'Submit request  ▷'}
            </button>
          </div>
        </form>
      </section>
    </>
  )
}
