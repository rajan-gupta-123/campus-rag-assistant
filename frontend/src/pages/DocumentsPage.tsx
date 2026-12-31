import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import type { DocumentRecord, HubScope } from '../api'
import { PageHeading } from '../components/PageHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatBytes, formatDate, toneForStatus } from '../utils'

export default function DocumentsPage({
  onNavigateToIngestion,
  canDelete,
  hub,
}: {
  onNavigateToIngestion?: () => void
  canDelete: boolean
  hub: HubScope
}) {
  const [documents, setDocuments] = useState<DocumentRecord[]>([])
  const [filter, setFilter] = useState('')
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

  const visible = useMemo(
    () => documents.filter((document) => document.filename.toLowerCase().includes(filter.toLowerCase())),
    [documents, filter],
  )

  const upload = async (files: FileList | null) => {
    if (!files?.length) return
    setBusy(true)
    setMessage('')
    setError('')
    try {
      for (const file of Array.from(files)) await api.upload(file, hub)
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
      await refresh()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Document cleanup is pending.')
      await refresh()
    }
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
          <h2>Uploaded files <span className="count-badge">{documents.length}</span></h2>
          <input
            className="filter-input"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            placeholder="⌕  Filter uploaded files"
            aria-label="Filter uploaded files"
          />
        </div>
        {!visible.length
          ? (
              <div className="empty-state">
                <h3>{documents.length ? 'No matching documents' : 'No documents uploaded yet'}</h3>
                <p>Upload an approved TXT or DOCX file to start building {hub === 'personal' ? 'your private study library' : 'the university library'}.</p>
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
            <button className="button button-outline" onClick={onNavigateToIngestion}>
              {hub === 'personal' ? 'View ingestion status →' : 'Proceed to RAG ingestion →'}
            </button>
          )}
        </div>
      </section>
    </>
  )
}
