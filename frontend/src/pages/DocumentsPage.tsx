import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import type { DocumentRecord, HubScope } from '../api'
import { PageHeading } from '../components/PageHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatBytes, formatDate, toneForStatus } from '../utils'

type HistoryRange = '90d' | 'all'

function getSessionUploadsKey(userId: string, hub: HubScope): string {
  return `scholarvault.session-uploads.${userId}.${hub}`
}

function loadSessionUploadIds(storageKey: string): string[] {
  try {
    const raw = window.sessionStorage.getItem(storageKey)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === 'string') : []
  } catch {
    return []
  }
}

function saveSessionUploadIds(storageKey: string, ids: string[]): void {
  try {
    if (ids.length === 0) {
      window.sessionStorage.removeItem(storageKey)
    } else {
      window.sessionStorage.setItem(storageKey, JSON.stringify(ids))
    }
  } catch {
    // Ignore storage quota or privacy-mode errors.
  }
}

export default function DocumentsPage({
  onNavigateToIngestion,
  canDelete,
  hub,
  userId,
}: {
  onNavigateToIngestion?: () => void
  canDelete: boolean
  hub: HubScope
  userId: string
}) {
  const storageKey = getSessionUploadsKey(userId, hub)
  const [documents, setDocuments] = useState<DocumentRecord[]>([])
  const [sessionUploadIds, setSessionUploadIds] = useState<string[]>(() => loadSessionUploadIds(storageKey))
  const [filter, setFilter] = useState('')
  const [historyOpen, setHistoryOpen] = useState(false)
  const [historySearch, setHistorySearch] = useState('')
  const [historyRange, setHistoryRange] = useState<HistoryRange>('90d')
  const [historyAnchorTime] = useState(() => Date.now())
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const refresh = useCallback(async () => {
    const result = await api.documents(hub)
    setDocuments(result.documents)
  }, [hub])

  useEffect(() => {
    let active = true
    api.documents(hub).then((result) => {
      if (active) setDocuments(result.documents)
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : 'Could not load documents.')
    })
    return () => { active = false }
  }, [hub])

  const sessionIdSet = useMemo(() => new Set(sessionUploadIds), [sessionUploadIds])

  const currentSessionDocuments = useMemo(
    () => documents.filter((document) => sessionIdSet.has(document.document_id)),
    [documents, sessionIdSet],
  )

  const olderDocuments = useMemo(
    () => documents.filter((document) => !sessionIdSet.has(document.document_id)),
    [documents, sessionIdSet],
  )

  const visible = useMemo(
    () => currentSessionDocuments.filter((document) =>
      document.filename.toLowerCase().includes(filter.toLowerCase())),
    [currentSessionDocuments, filter],
  )

  const visibleHistory = useMemo(() => {
    const searchTerm = historySearch.trim().toLowerCase()
    const cutoff = historyRange === '90d' ? historyAnchorTime - 90 * 24 * 60 * 60 * 1000 : 0
    return olderDocuments.filter((document) => {
      if (searchTerm && !document.filename.toLowerCase().includes(searchTerm)) return false
      if (cutoff && new Date(document.uploaded_at).getTime() < cutoff) return false
      return true
    })
  }, [olderDocuments, historySearch, historyRange, historyAnchorTime])

  const upload = async (files: FileList | null) => {
    if (!files?.length) return
    setBusy(true)
    setMessage('')
    setError('')
    try {
      const uploadedIds: string[] = []
      for (const file of Array.from(files)) {
        const created = await api.upload(file, hub)
        uploadedIds.push(created.document_id)
      }
      setSessionUploadIds((previous) => {
        const next = Array.from(new Set([...previous, ...uploadedIds]))
        saveSessionUploadIds(storageKey, next)
        return next
      })
      setMessage(`${files.length} file${files.length === 1 ? '' : 's'} uploaded successfully.`)
      await refresh()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Upload failed.')
    } finally {
      setBusy(false)
    }
  }

  const remove = async (document: DocumentRecord) => {
    if (!window.confirm(`Retire ${document.filename}? It will be hidden from assistant search.`)) return
    setError('')
    try {
      await api.removeDocument(document.document_id)
      setSessionUploadIds((previous) => {
        const next = previous.filter((id) => id !== document.document_id)
        saveSessionUploadIds(storageKey, next)
        return next
      })
      await refresh()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Document cleanup is pending.')
      await refresh()
    }
  }

  const hasPendingOrFailed = useMemo(
    () => documents.some(
      (document) => document.upload_status === 'uploaded' && ['pending', 'failed', 'queued', 'processing'].includes(document.ingestion_status),
    ),
    [documents],
  )

  const proceedToIngestion = () => {
    if (!onNavigateToIngestion) return
    if (hub === 'university' && currentSessionDocuments.length === 0 && !hasPendingOrFailed) {
      setMessage('')
      setError('Please upload at least one file before proceeding to RAG ingestion.')
      return
    }
    if (hub === 'personal' && documents.length === 0) {
      setMessage('')
      setError('Please upload at least one file before viewing ingestion status.')
      return
    }
    setError('')
    onNavigateToIngestion()
  }

  return (
    <>
      <PageHeading
        title={hub === 'personal' ? 'Personal Study Hub' : 'Documents Upload'}
        description={hub === 'personal'
          ? 'Upload .txt or .docx study materials that only you can access.'
          : 'Upload .txt or .docx documents to the shared university library.'}
      >
        <StatusBadge tone="good">{hub === 'personal' ? 'Private to you' : 'University shared'}</StatusBadge>
      </PageHeading>
      <section className="panel upload-panel">
        <label
          className={`drop-zone ${dragging ? 'drop-zone-active' : ''}`}
          htmlFor="file-upload"
          onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault()
            setDragging(false)
            void upload(event.dataTransfer.files)
          }}
        >
          <span className="upload-icon" aria-hidden="true">⇧</span>
          <strong>{busy ? 'Uploading documents…' : 'Drop .txt or .docx files here'}</strong>
          <small>Supported formats: plain text (.txt) and Word documents (.docx), up to 10 MB per file</small>
          <span className="button button-primary">Choose files</span>
        </label>
        <input
          id="file-upload"
          className="visually-hidden"
          type="file"
          accept=".txt,.docx,text/plain,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          multiple
          disabled={busy}
          onChange={(event) => { void upload(event.target.files); event.currentTarget.value = '' }}
        />
      </section>
      {(message || error) && (
        <p className={error ? 'inline-error' : 'inline-success'} role={error ? 'alert' : 'status'}>
          {error || message}
        </p>
      )}
      <section className="panel document-panel">
        <div className="panel-heading">
          <h2>Uploaded files <span className="count-badge">{currentSessionDocuments.length}</span></h2>
          <div className="heading-actions">
            <input
              className="filter-input"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder="⌕  Filter uploaded files"
              aria-label="Filter uploaded files"
            />
            <button
              className="button button-outline"
              type="button"
              onClick={() => setHistoryOpen(true)}
            >
              ↺ Upload history{olderDocuments.length ? ` (${olderDocuments.length})` : ''}
            </button>
          </div>
        </div>
        {!visible.length
          ? (
              <div className="empty-state">
                <h3>{currentSessionDocuments.length ? 'No matching documents' : 'No files uploaded in this session yet'}</h3>
                <p>
                  {olderDocuments.length
                    ? 'Older uploaded files are tucked away in Upload history so your workspace stays clean.'
                    : `Upload an approved TXT or DOCX file to start building ${hub === 'personal' ? 'your private study library' : 'the university library'}.`}
                </p>
              </div>
            )
          : (
              <ul className="document-list">
                {visible.map((document) => (
                  <li className="document-row" key={document.document_id}>
                    <span className="file-icon" aria-hidden="true">▤</span>
                    <div className="document-info">
                      <strong>{document.filename}</strong>
                      <small>{document.file_type.toUpperCase()} &nbsp; {formatBytes(document.file_size_bytes)} &nbsp; {formatDate(document.uploaded_at)}</small>
                    </div>
                    <StatusBadge tone={toneForStatus(document.upload_status === 'uploaded' ? document.ingestion_status : 'failed')}>
                      {document.upload_status === 'uploaded'
                        ? (document.ingestion_status === 'pending' ? 'Pending ingestion' : document.ingestion_status)
                        : 'Upload failed'}
                    </StatusBadge>
                    {canDelete && (
                      <button className="icon-button" aria-label={`Retire ${document.filename}`} onClick={() => void remove(document)}>
                        ⌫
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
        <div className="panel-footer">
          <span>
            {hub === 'personal'
              ? 'Your uploads are indexed automatically and stay private to your account.'
              : 'University documents are shared with all users; administrators manage indexing.'}
          </span>
          {onNavigateToIngestion && (
            <button className="button button-outline" type="button" onClick={proceedToIngestion}>
              {hub === 'personal' ? 'View ingestion status →' : 'Proceed to RAG ingestion →'}
            </button>
          )}
        </div>
      </section>

      {historyOpen && (
        <div
          className="modal-backdrop"
          role="presentation"
          onClick={() => setHistoryOpen(false)}
        >
          <div
            className="modal-dialog history-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="upload-history-title"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-header">
              <div className="modal-title-group">
                <span className="file-icon" aria-hidden="true">▤</span>
                <div>
                  <h2 id="upload-history-title">Upload history</h2>
                  <p>Browse older .txt and .docx files uploaded in this hub.</p>
                </div>
              </div>
              <button
                className="icon-button modal-close"
                type="button"
                aria-label="Close upload history"
                onClick={() => setHistoryOpen(false)}
              >
                ×
              </button>
            </div>

            <div className="history-toolbar">
              <div className="history-field">
                <label htmlFor="history-search">Search older files</label>
                <input
                  id="history-search"
                  className="filter-input history-search-input"
                  value={historySearch}
                  onChange={(event) => setHistorySearch(event.target.value)}
                  placeholder="⌕  Filter by file name..."
                />
              </div>
              <button
                className="button button-outline history-range-button"
                type="button"
                onClick={() => setHistoryRange((current) => (current === '90d' ? 'all' : '90d'))}
              >
                {historyRange === '90d' ? 'Last 90 days' : 'All time'}
              </button>
            </div>

            <div className="history-table-wrap">
              {visibleHistory.length ? (
                <table className="history-table">
                  <thead>
                    <tr>
                      <th>File name</th>
                      <th>Uploaded on</th>
                      <th>Size</th>
                      <th>Status</th>
                      {canDelete && <th>Action</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {visibleHistory.map((document) => (
                      <tr key={document.document_id}>
                        <td>
                          <div className="history-file-cell">
                            <span className="history-file-glyph" aria-hidden="true">▤</span>
                            <div>
                              <strong>{document.filename}</strong>
                              <small>{document.file_type.toUpperCase()}</small>
                            </div>
                          </div>
                        </td>
                        <td className="history-meta">{formatDate(document.uploaded_at)}</td>
                        <td className="history-meta">{formatBytes(document.file_size_bytes)}</td>
                        <td>
                          <StatusBadge tone={toneForStatus(document.upload_status === 'uploaded' ? document.ingestion_status : 'failed')}>
                            {document.upload_status === 'uploaded'
                              ? (document.ingestion_status === 'pending' ? 'Pending ingestion' : document.ingestion_status)
                              : 'Upload failed'}
                          </StatusBadge>
                        </td>
                        {canDelete && (
                          <td>
                            <button
                              className="icon-button"
                              type="button"
                              aria-label={`Retire ${document.filename}`}
                              onClick={() => void remove(document)}
                            >
                              ⌫
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <div className="empty-state compact">
                  <p>{olderDocuments.length ? 'No older files match your filter.' : 'No older uploaded files yet.'}</p>
                </div>
              )}
            </div>

            <div className="modal-footer">
              <span className="muted">
                Showing {visibleHistory.length} older {visibleHistory.length === 1 ? 'file' : 'files'}
              </span>
              <button
                className="button button-primary"
                type="button"
                onClick={() => setHistoryOpen(false)}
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
