import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import type { DocumentRecord, HubScope, IngestionJob } from '../api'
import { PageHeading } from '../components/PageHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatBytes, formatDate, toneForStatus } from '../utils'

export default function IngestionPage({ hub }: { hub: HubScope }) {
  const [documents, setDocuments] = useState<DocumentRecord[]>([])
  const [jobs, setJobs] = useState<IngestionJob[]>([])
  const [error, setError] = useState('')
  const [busyDocument, setBusyDocument] = useState('')
  const [busyJob, setBusyJob] = useState('')

  const refresh = useCallback(async () => {
    const [documentResult, jobResult] = await Promise.all([api.documents(hub), api.jobs(hub)])
    setDocuments(documentResult.documents)
    setJobs(jobResult.jobs)
  }, [hub])

  useEffect(() => {
    let active = true
    const poll = () => refresh().catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : 'Could not refresh ingestion status.')
    })
    void poll()
    const timer = window.setInterval(() => { void poll() }, 2000)
    return () => { active = false; window.clearInterval(timer) }
  }, [refresh])

  const start = async (documentId: string) => {
    setBusyDocument(documentId)
    setError('')
    try {
      await api.startIngestion(documentId, hub)
      await refresh()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not start ingestion.')
    } finally {
      setBusyDocument('')
    }
  }

  const retry = async (jobId: string) => {
    setBusyJob(jobId)
    setError('')
    try {
      await api.retry(jobId, hub)
      await refresh()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not retry ingestion.')
    } finally {
      setBusyJob('')
    }
  }

  const readyDocuments = documents.filter(
    (document) => ['pending', 'failed'].includes(document.ingestion_status) && document.upload_status === 'uploaded',
  )
  const runningJobs = jobs.filter((job) => job.status === 'queued' || job.status === 'processing')
  const recentJobs = jobs.filter((job) => job.status === 'completed' || job.status === 'failed').slice(0, 5)

  return (
    <>
      <PageHeading
        title={hub === 'personal' ? 'Personal Study Ingestion' : 'University RAG Ingestion'}
        description={hub === 'personal'
          ? 'Index only your personal study files for private assistant search.'
          : 'Index shared university documents for University Hub search.'}
      />
      {error && <p className="inline-error" role="alert">{error}</p>}
      <section className="panel ingestion-candidates">
        <div className="panel-heading">
          <h2>Ready to ingest</h2>
          <span className="muted">Select uploaded documents manually</span>
        </div>
        {!readyDocuments.length
          ? (
              <div className="empty-state">
                <h3>Everything is up to date</h3>
                <p>Newly uploaded or failed documents will appear here.</p>
              </div>
            )
          : readyDocuments.map((document) => (
              <div className="ingestion-document" key={document.document_id}>
                <span className="file-icon" aria-hidden="true">▤</span>
                <div className="document-info">
                  <strong>{document.filename}</strong>
                  <small>{document.file_type.toUpperCase()} · {formatBytes(document.file_size_bytes)}</small>
                </div>
                <StatusBadge tone={toneForStatus(document.ingestion_status)}>{document.ingestion_status}</StatusBadge>
                <button
                  className="button button-primary"
                  disabled={busyDocument === document.document_id}
                  onClick={() => void start(document.document_id)}
                >
                  {busyDocument === document.document_id ? 'Queueing…' : 'Start ingestion'}
                </button>
              </div>
            ))}
      </section>
      <section className="panel pipeline-panel">
        <div className="panel-heading">
          <h2>Active jobs</h2>
          <span className="muted">Status refreshes automatically</span>
        </div>
        {!runningJobs.length
          ? <div className="empty-state compact"><p>No ingestion jobs are running.</p></div>
          : runningJobs.map((job) => {
              const document = documents.find((item) => item.document_id === job.document_id)
              return (
                <article className="job-card" key={job.job_id}>
                  <div className="job-summary">
                    <div className="file-icon" aria-hidden="true">▤</div>
                    <div className="document-info">
                      <strong>{document?.filename ?? 'Document'}</strong>
                      <small>{job.status === 'queued'
                        ? 'Waiting for worker'
                        : job.status_message || `Current stage: ${job.current_stage?.replaceAll('_', ' ') ?? 'starting'}`}</small>
                    </div>
                    <StatusBadge tone="warn">{`${job.status} · ${job.progress}%`}</StatusBadge>
                  </div>
                  <div className="progress-track" role="progressbar" aria-label="Ingestion progress" aria-valuenow={job.progress} aria-valuemin={0} aria-valuemax={100}>
                    <span style={{ width: `${job.progress}%` }} />
                  </div>
                  <ol className="stage-list">
                    {job.stages.map((stage) => (
                      <li key={stage.name} className={`stage-${stage.status}`}>
                        <span className="stage-dot" />
                        <span>{stage.name.replaceAll('_', ' ')}</span>
                        <StatusBadge tone={toneForStatus(stage.status)}>{stage.status}</StatusBadge>
                      </li>
                    ))}
                  </ol>
                </article>
              )
            })}
      </section>
      {!!recentJobs.length && (
        <section className="panel recent-panel">
          <div className="panel-heading"><h2>Recent runs</h2></div>
          {recentJobs.map((job) => {
            const document = documents.find((item) => item.document_id === job.document_id)
            return (
              <div className="recent-row" key={job.job_id}>
                <div className="document-info">
                  <strong>{document?.filename ?? 'Document'}</strong>
                  <small>{formatDate(job.created_at)} {job.total_chunks ? `· ${job.total_chunks} chunks` : ''}</small>
                  {job.error_message && <small className="error-text">{job.error_message}</small>}
                </div>
                <StatusBadge tone={toneForStatus(job.status)}>{job.status}</StatusBadge>
                {job.status === 'failed' && (
                  <button
                    className="button button-outline"
                    disabled={busyJob === job.job_id}
                    onClick={() => void retry(job.job_id)}
                  >
                    {busyJob === job.job_id ? 'Retrying…' : 'Retry'}
                  </button>
                )}
              </div>
            )
          })}
        </section>
      )}
    </>
  )
}
