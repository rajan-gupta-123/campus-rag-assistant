import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import type { FeedbackRecord, FeedbackSummary } from '../api'
import { PageHeading } from '../components/PageHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatDate } from '../utils'

type HubFilter = 'all' | 'university' | 'personal'
type RatingFilter = 'all' | 'low' | 'mid' | 'high'

const PAGE_SIZE = 10

function ratingTone(score: number): 'good' | 'warn' | 'bad' {
  if (score >= 4) return 'good'
  if (score === 3) return 'warn'
  return 'bad'
}

function emptySummary(): FeedbackSummary {
  return {
    total_count: 0,
    average_rating: 0,
    low_rating_count: 0,
    rating_breakdown: { '1': 0, '2': 0, '3': 0, '4': 0, '5': 0 },
    top_tags: [],
  }
}

export default function FeedbackPage() {
  const [summary, setSummary] = useState<FeedbackSummary>(emptySummary)
  const [records, setRecords] = useState<FeedbackRecord[]>([])
  const [hubFilter, setHubFilter] = useState<HubFilter>('all')
  const [ratingFilter, setRatingFilter] = useState<RatingFilter>('all')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  const [selected, setSelected] = useState<FeedbackRecord | null>(null)

  useEffect(() => {
    let active = true
    api.feedback()
      .then((response) => {
        if (!active) return
        setSummary(response.summary)
        setRecords(response.feedback)
        setError('')
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : 'Could not load feedback.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [reload])

  const refresh = () => {
    setLoading(true)
    setError('')
    setReload((value) => value + 1)
  }

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase()
    return records.filter((item) => {
      if (hubFilter !== 'all' && item.hub_scope !== hubFilter) return false
      if (ratingFilter === 'low' && item.rating > 2) return false
      if (ratingFilter === 'mid' && item.rating !== 3) return false
      if (ratingFilter === 'high' && item.rating < 4) return false
      if (!query) return true
      return [
        item.user_name,
        item.user_email,
        item.comment ?? '',
        ...item.tags,
      ].some((field) => field.toLowerCase().includes(query))
    })
  }, [records, hubFilter, ratingFilter, search])

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pageStart = (safePage - 1) * PAGE_SIZE
  const visible = filtered.slice(pageStart, pageStart + PAGE_SIZE)
  const topTag = summary.top_tags[0]

  const updateHubFilter = (next: HubFilter) => {
    setHubFilter(next)
    setPage(1)
  }

  const updateRatingFilter = (next: RatingFilter) => {
    setRatingFilter(next)
    setPage(1)
  }

  return (
    <>
      <PageHeading
        title="Feedback"
        description="Monitor AI Assistant ratings, tags, and opted-in chat snapshots."
      >
        <button className="button button-outline" type="button" onClick={refresh} disabled={loading}>
          {loading ? 'Loading…' : '↻ Refresh'}
        </button>
      </PageHeading>

      {error && <p className="inline-error" role="alert">{error}</p>}

      <section className="feedback-kpi-grid" aria-label="Feedback summary">
        <article className="panel feedback-kpi-card">
          <small>Average rating</small>
          <strong>{summary.total_count ? `${summary.average_rating.toFixed(1)} / 5 ★` : '—'}</strong>
        </article>
        <article className="panel feedback-kpi-card">
          <small>Total reviews</small>
          <strong>{summary.total_count}</strong>
        </article>
        <article className={`panel feedback-kpi-card ${summary.low_rating_count > 0 ? 'kpi-warn' : ''}`}>
          <small>Needs review (1–2★)</small>
          <strong>{summary.low_rating_count}</strong>
        </article>
        <article className="panel feedback-kpi-card">
          <small>Top tag</small>
          <strong>{topTag ? topTag.tag : '—'}</strong>
          {topTag && <span className="muted">{topTag.count} mentions</span>}
        </article>
      </section>

      <section className="panel feedback-breakdown-panel">
        <div className="panel-heading">
          <h2>Rating breakdown</h2>
          <span className="muted">{summary.total_count} total</span>
        </div>
        <div className="rating-bars">
          {[5, 4, 3, 2, 1].map((score) => {
            const count = summary.rating_breakdown[String(score)] ?? 0
            const percent = summary.total_count ? Math.round((count / summary.total_count) * 100) : 0
            return (
              <div className="rating-bar-row" key={score}>
                <span className="rating-bar-label">{score}★</span>
                <div className="rating-bar-track" aria-hidden="true">
                  <span
                    className={`rating-bar-fill fill-${ratingTone(score)}`}
                    style={{ width: `${percent}%` }}
                  />
                </div>
                <span className="rating-bar-meta">{count} ({percent}%)</span>
              </div>
            )
          })}
        </div>
      </section>

      <section className="panel feedback-list-panel">
        <div className="feedback-toolbar">
          <div className="feedback-filter-group" role="group" aria-label="Filter by hub">
            {([
              ['all', 'All hubs'],
              ['university', 'University'],
              ['personal', 'Personal'],
            ] as const).map(([value, label]) => (
              <button
                key={value}
                type="button"
                className={`filter-pill ${hubFilter === value ? 'active' : ''}`}
                onClick={() => updateHubFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="feedback-filter-group" role="group" aria-label="Filter by rating">
            {([
              ['all', 'All ratings'],
              ['low', '1–2★'],
              ['mid', '3★'],
              ['high', '4–5★'],
            ] as const).map(([value, label]) => (
              <button
                key={value}
                type="button"
                className={`filter-pill ${ratingFilter === value ? 'active' : ''}`}
                onClick={() => updateRatingFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <input
            className="filter-input feedback-admin-search"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value)
              setPage(1)
            }}
            placeholder="⌕  Search user, tag, or comment"
            aria-label="Search feedback"
          />
        </div>

        {loading && !records.length ? (
          <div className="empty-state compact"><p>Loading feedback…</p></div>
        ) : !visible.length ? (
          <div className="empty-state compact">
            <h3>{records.length ? 'No matching feedback' : 'No feedback submitted yet'}</h3>
            <p>
              {records.length
                ? 'Try clearing a filter or search term.'
                : 'Feedback submitted when users clear a chat or sign out will appear here.'}
            </p>
          </div>
        ) : (
          <ul className="feedback-admin-list">
            {visible.map((item) => (
              <li className="feedback-admin-row" key={item.feedback_id}>
                <div className="feedback-admin-user">
                  <strong>{item.user_name || 'Unknown user'}</strong>
                  <small>{item.user_email || item.user_role}</small>
                </div>
                <div className="feedback-admin-main">
                  <div className="feedback-admin-meta">
                    <StatusBadge tone={ratingTone(item.rating)}>{`${item.rating}★`}</StatusBadge>
                    <StatusBadge>{item.hub_scope === 'university' ? 'University' : 'Personal'}</StatusBadge>
                    <span className="muted">
                      {item.trigger === 'logout' ? 'Sign out' : 'Clear chat'}
                      {item.created_at ? ` · ${formatDate(item.created_at)}` : ''}
                    </span>
                  </div>
                  {item.tags.length > 0 && (
                    <div className="feedback-admin-tags">
                      {item.tags.map((tag) => (
                        <span className="feedback-mini-tag" key={tag}>{tag}</span>
                      ))}
                    </div>
                  )}
                  {item.comment && <p className="feedback-admin-comment">“{item.comment}”</p>}
                </div>
                <div className="feedback-admin-action">
                  {item.include_chat && item.messages.length > 0 ? (
                    <button
                      className="button button-outline"
                      type="button"
                      onClick={() => setSelected(item)}
                    >
                      View chat
                    </button>
                  ) : (
                    <span className="muted feedback-no-snapshot">No snapshot</span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}

        {filtered.length > 0 && (
          <div className="panel-footer feedback-pagination">
            <span>
              Showing {pageStart + 1}–{Math.min(pageStart + PAGE_SIZE, filtered.length)} of {filtered.length} {filtered.length === 1 ? 'review' : 'reviews'}
            </span>
            <div className="pagination-controls">
              <button
                className="button button-outline"
                type="button"
                disabled={safePage <= 1}
                onClick={() => setPage((current) => Math.max(1, current - 1))}
              >
                ← Prev
              </button>
              <span className="pagination-page">{safePage} / {totalPages}</span>
              <button
                className="button button-outline"
                type="button"
                disabled={safePage >= totalPages}
                onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
              >
                Next →
              </button>
            </div>
          </div>
        )}
      </section>

      {selected && (
        <div
          className="modal-backdrop"
          role="presentation"
          onClick={() => setSelected(null)}
        >
          <div
            className="modal-dialog history-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="feedback-snapshot-title"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-header">
              <div className="modal-title-group">
                <span className="file-icon" aria-hidden="true">★</span>
                <div>
                  <h2 id="feedback-snapshot-title">
                    {selected.user_name || 'User'} · {selected.rating}★ ({selected.hub_scope})
                  </h2>
                  <p>
                    {selected.user_email}
                    {selected.created_at ? ` · ${formatDate(selected.created_at)}` : ''}
                  </p>
                </div>
              </div>
              <button
                className="icon-button modal-close"
                type="button"
                aria-label="Close chat snapshot"
                onClick={() => setSelected(null)}
              >
                ×
              </button>
            </div>

            <div className="snapshot-dialog-body">
              {selected.comment && (
                <p className="feedback-admin-comment snapshot-comment">“{selected.comment}”</p>
              )}
              {selected.messages.map((turn, index) => (
                <div className="snapshot-turn" key={`${index}-${turn.question.slice(0, 20)}`}>
                  <div className="snapshot-question">
                    <strong>Q{index + 1}:</strong> {turn.question}
                  </div>
                  {turn.answer && (
                    <div className="snapshot-answer">{turn.answer}</div>
                  )}
                  {turn.sources.length > 0 && (
                    <div className="snapshot-sources">
                      {turn.sources.map((source, sourceIndex) => (
                        <span className="source-pill" key={`${source.document_id}-${source.chunk_index}-${sourceIndex}`}>
                          {source.filename} · chunk {source.chunk_index + 1}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>

            <div className="modal-footer">
              <span className="muted">
                {selected.messages.length} saved {selected.messages.length === 1 ? 'exchange' : 'exchanges'}
              </span>
              <button
                className="button button-primary"
                type="button"
                onClick={() => setSelected(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
