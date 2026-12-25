import { useEffect, useState } from 'react'
import { api } from '../api'
import type { HealthSnapshot } from '../api'
import { PageHeading } from '../components/PageHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatDate, toneForStatus } from '../utils'

function serviceLabel(name: string) {
  const labels: Record<string, string> = {
    s3: 'Amazon S3',
    mongodb: 'MongoDB',
    qdrant: 'Qdrant Vector DB',
    api: 'API Server',
    gemini: 'Google Gemini',
  }
  return labels[name] ?? 'OpenAI'
}

function serviceIcon(name: string) {
  const icons: Record<string, string> = {
    s3: '☁',
    mongodb: '◉',
    qdrant: '⌘',
    api: '▣',
    gemini: '✦',
  }
  return icons[name] ?? '✦'
}

export default function HealthPage() {
  const [snapshot, setSnapshot] = useState<HealthSnapshot | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const check = async () => {
    setBusy(true)
    setError('')
    try {
      setSnapshot(await api.health())
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Health check failed.')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    let active = true
    api.health().then((result) => {
      if (active) setSnapshot(result)
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : 'Health check failed.')
    })
    return () => { active = false }
  }, [])

  return (
    <>
      <PageHeading
        title="System Health"
        description="Live connectivity checks for storage, databases, AI providers, and the API server."
      >
        <button className="button button-primary" onClick={() => void check()} disabled={busy}>
          {busy ? 'Checking…' : '⟳  Run health check'}
        </button>
      </PageHeading>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {!snapshot && busy && <div className="panel empty-state">Checking connected services…</div>}
      {snapshot && (
        <>
          <div className="health-grid">
            {snapshot.services.map((service) => (
              <article className="panel health-card" key={service.name}>
                <div className="health-card-heading">
                  <span className="service-icon" aria-hidden="true">{serviceIcon(service.name)}</span>
                  <div>
                    <h2>{serviceLabel(service.name)}</h2>
                    <small>{service.message ?? (service.latency_ms === undefined
                      ? 'Connectivity status'
                      : `${service.latency_ms} ms response`)}</small>
                  </div>
                  <StatusBadge tone={toneForStatus(service.status)}>{service.status}</StatusBadge>
                </div>
                {service.latency_ms !== undefined && (
                  <div className="health-metric">
                    <span>Latency</span>
                    <strong>{service.latency_ms} ms</strong>
                  </div>
                )}
              </article>
            ))}
          </div>
          <section className="panel diagnostic-panel">
            <div className="panel-heading">
              <h2>Recent diagnostics</h2>
              <span className="muted">Last checked: {formatDate(snapshot.checked_at)}</span>
            </div>
            <ul className="diagnostic-list">
              {snapshot.services.map((service) => (
                <li key={service.name}>
                  <span className={`diagnostic-dot dot-${toneForStatus(service.status)}`} />
                  <span>{service.name} {service.status === 'healthy'
                    ? 'connectivity check passed'
                    : service.message ?? `status is ${service.status}`}</span>
                  <StatusBadge tone={toneForStatus(service.status)}>{service.status}</StatusBadge>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </>
  )
}
