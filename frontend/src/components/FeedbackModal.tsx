import { useMemo, useState } from 'react'
import { api } from '../api'
import type { HubScope } from '../api'
import type { ChatTurn } from '../chatSession'

const RATING_LABELS: Record<number, string> = {
  1: 'Poor',
  2: 'Needs work',
  3: 'Okay',
  4: 'Helpful',
  5: 'Great',
}

const FEEDBACK_TAGS = [
  'Accurate',
  'Helpful citations',
  'Clear explanation',
  'Missing detail',
  'Off-topic',
]

export function FeedbackModal({
  hub,
  trigger,
  turns,
  onSkip,
  onSubmitted,
  onClose,
}: {
  hub: HubScope
  trigger: 'clear_chat' | 'logout'
  turns: ChatTurn[]
  onSkip: () => void
  onSubmitted: () => void
  onClose: () => void
}) {
  const [rating, setRating] = useState(0)
  const [selectedTags, setSelectedTags] = useState<string[]>([])
  const [comment, setComment] = useState('')
  const [includeChat, setIncludeChat] = useState(hub === 'university')
  const [previewOpen, setPreviewOpen] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const answeredTurns = useMemo(
    () => turns.filter((turn) => turn.answer !== undefined),
    [turns],
  )
  const citedFiles = useMemo(() => {
    const unique = new Set<string>()
    for (const turn of turns) {
      for (const source of turn.sources ?? []) {
        unique.add(source.filename)
      }
    }
    return Array.from(unique)
  }, [turns])

  const firstTurn = turns[0]
  const previewTime = firstTurn?.createdAt
    ? new Date(firstTurn.createdAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : ''
  const actionLabel = trigger === 'clear_chat' ? 'clear' : 'sign out'
  const titleText = trigger === 'clear_chat'
    ? 'Rate this session & clear chat'
    : 'Rate this session & sign out'

  const toggleTag = (tag: string) => {
    setSelectedTags((current) =>
      current.includes(tag) ? current.filter((item) => item !== tag) : [...current, tag],
    )
  }

  const handleSubmit = async () => {
    if (rating < 1 || submitting) return
    setSubmitting(true)
    setError('')
    try {
      await api.submitFeedback({
        hub,
        trigger,
        rating,
        tags: selectedTags,
        comment: comment.trim() || undefined,
        message_count: turns.length * 2,
        include_chat: includeChat,
        messages: includeChat
          ? turns.slice(0, 100).map((turn) => ({
              question: turn.question.slice(0, 2000),
              answer: (turn.answer ?? '').slice(0, 8000),
              sources: (turn.sources ?? []).slice(0, 20).map((source) => ({
                document_id: source.document_id,
                filename: source.filename,
                chunk_index: source.chunk_index,
              })),
            }))
          : [],
      })
      onSubmitted()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not submit feedback.')
      setSubmitting(false)
    }
  }

  return (
    <div
      className="modal-backdrop feedback-backdrop"
      role="presentation"
      onClick={onClose}
    >
      <div
        className="modal-dialog feedback-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="feedback-modal-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="feedback-header">
          <div>
            <h2 id="feedback-modal-title">{titleText}</h2>
            <p>Only the 1–5 star rating is required to submit; tags, comment, and chat snapshot are optional.</p>
          </div>
          <button
            className="icon-button modal-close"
            type="button"
            aria-label="Close feedback modal"
            onClick={onClose}
          >
            ×
          </button>
        </div>

        <div className="feedback-body">
          <div className="feedback-section">
            <div className="feedback-label-row">
              <div className="feedback-label-group">
                <strong>Overall rating</strong>
                <span className="feedback-required-pill">Required</span>
              </div>
              {rating > 0 && (
                <span className="feedback-rating-readout">
                  {rating} / 5 · {RATING_LABELS[rating]}
                </span>
              )}
            </div>
            <div className="feedback-stars" role="radiogroup" aria-label="Overall rating">
              {[1, 2, 3, 4, 5].map((value) => {
                const filled = value <= rating
                return (
                  <button
                    key={value}
                    type="button"
                    role="radio"
                    aria-checked={rating === value}
                    aria-label={`${value} star${value === 1 ? '' : 's'} — ${RATING_LABELS[value]}`}
                    className={`feedback-star-card ${filled ? 'filled' : ''}`}
                    onClick={() => setRating(value)}
                  >
                    <span className="feedback-star-icon" aria-hidden="true">
                      {filled ? '★' : '☆'}
                    </span>
                    <span className="feedback-star-number">{value}</span>
                  </button>
                )
              })}
            </div>
          </div>

          <div className="feedback-section">
            <div className="feedback-label-row">
              <strong>Tags</strong>
              <span className="feedback-optional">Optional</span>
            </div>
            <div className="feedback-tags">
              {FEEDBACK_TAGS.map((tag) => {
                const selected = selectedTags.includes(tag)
                return (
                  <button
                    key={tag}
                    type="button"
                    aria-pressed={selected}
                    className={`feedback-tag-chip ${selected ? 'selected' : ''}`}
                    onClick={() => toggleTag(tag)}
                  >
                    {selected && <span aria-hidden="true">✓</span>}
                    {tag}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="feedback-section">
            <div className="feedback-label-row">
              <label htmlFor="feedback-comment"><strong>Comment</strong></label>
              <span className="feedback-optional">Optional</span>
            </div>
            <textarea
              id="feedback-comment"
              className="feedback-comment"
              rows={3}
              maxLength={1000}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              placeholder="Share what worked well or what could be improved..."
            />
          </div>

          <div className="feedback-snapshot-card">
            <div className="feedback-snapshot-top">
              <label className="feedback-snapshot-toggle">
                <input
                  type="checkbox"
                  checked={includeChat}
                  onChange={(event) => setIncludeChat(event.target.checked)}
                />
                <span>
                  <strong>Include chat snapshot</strong>
                  <small>
                    Optional · {turns.length + answeredTurns.length} messages · {citedFiles.length} cited {citedFiles.length === 1 ? 'file' : 'files'}
                  </small>
                </span>
              </label>
              <button
                className="feedback-preview-toggle"
                type="button"
                aria-expanded={previewOpen}
                onClick={() => setPreviewOpen((open) => !open)}
              >
                Preview {previewOpen ? '▾' : '▸'}
              </button>
            </div>
            {previewOpen && (
              <div className="feedback-snapshot-preview">
                <div className="feedback-snapshot-meta">
                  <span>{hub === 'personal' ? 'Personal Study Hub' : 'University Hub'}{previewTime ? ` · ${previewTime}` : ''}</span>
                  <span className="feedback-snapshot-file">
                    {citedFiles[0] ?? 'No cited files'}
                  </span>
                </div>
                {firstTurn && (
                  <p className="feedback-snapshot-snippet">
                    “{firstTurn.question.slice(0, 110)}{firstTurn.question.length > 110 ? '…' : ''}”
                    {firstTurn.answer ? ' → Grounded answer with source citations.' : ''}
                  </p>
                )}
              </div>
            )}
          </div>

          {error && <p className="inline-error feedback-error" role="alert">{error}</p>}
        </div>

        <div className="feedback-footer">
          <button
            className="button button-outline feedback-skip-button"
            type="button"
            disabled={submitting}
            onClick={onSkip}
          >
            Skip &amp; {actionLabel}
          </button>
          <button
            className="button button-primary"
            type="button"
            disabled={rating < 1 || submitting}
            onClick={() => void handleSubmit()}
          >
            {submitting ? 'Submitting…' : `Submit & ${actionLabel}`}
          </button>
        </div>
      </div>
    </div>
  )
}
