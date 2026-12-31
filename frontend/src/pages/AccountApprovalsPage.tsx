import { useEffect, useState } from 'react'
import { api } from '../api'
import type { AccountApproval } from '../api'

type Filter = 'all' | AccountApproval['status']

const filters: Filter[] = ['all', 'pending', 'approved', 'denied']

export default function AccountApprovalsPage({
  onPendingCountChange,
}: {
  onPendingCountChange?: (count: number) => void
}) {
  const [requests, setRequests] = useState<AccountApproval[]>([])
  const [filter, setFilter] = useState<Filter>('all')
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyRequestId, setBusyRequestId] = useState('')
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let active = true
    api.accountApprovals().then(({ requests: items }) => {
      if (active) {
        setRequests(items)
        onPendingCountChange?.(items.filter((item) => item.status === 'pending').length)
      }
    }).catch((requestError) => {
      if (active) setError(requestError instanceof Error ? requestError.message : 'Could not load account requests.')
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [reload, onPendingCountChange])

  const retryLoading = () => {
    setLoading(true)
    setError('')
    setReload((value) => value + 1)
  }

  const decide = async (requestId: string, decision: 'approve' | 'deny') => {
    setBusyRequestId(requestId)
    setError('')
    try {
      const response = decision === 'approve'
        ? await api.approveAccountRequest(requestId)
        : await api.denyAccountRequest(requestId)
      setRequests((current) => {
        const next = current.map((item) =>
          item.request_id === requestId ? response.request : item,
        )
        onPendingCountChange?.(next.filter((item) => item.status === 'pending').length)
        return next
      })
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not update this account request.')
    } finally {
      setBusyRequestId('')
    }
  }

  const searchTerm = search.trim().toLocaleLowerCase()
  const visibleRequests = requests.filter((request) => {
    if (filter !== 'all' && request.status !== filter) return false
    if (!searchTerm) return true
    return [request.name, request.email, request.student_id ?? '', request.teacher_id ?? '']
      .some((value) => value.toLocaleLowerCase().includes(searchTerm))
  })
  const pendingCount = requests.filter((request) => request.status === 'pending').length

  return (
    <>
      <header className="page-heading approval-page-heading">
        <div>
          <h1>Account Approval</h1>
          <p>Review student and teacher sign-up requests and manage workspace access.</p>
        </div>
        <span className="badge badge-warn"><span />{pendingCount} pending {pendingCount === 1 ? 'request' : 'requests'}</span>
      </header>
      <section className="panel approval-panel" aria-label="Account requests">
        <div className="approval-toolbar">
          <div className="approval-filters" role="group" aria-label="Filter account requests">
            {filters.map((item) => {
              const count = item === 'all'
                ? requests.length
                : requests.filter((request) => request.status === item).length
              const label = item.charAt(0).toUpperCase() + item.slice(1)
              return (
                <button
                  key={item}
                  className={filter === item ? 'selected' : ''}
                  type="button"
                  aria-pressed={filter === item}
                  onClick={() => setFilter(item)}
                >
                  {label} ({count})
                </button>
              )
            })}
          </div>
          <input
            className="approval-search"
            aria-label="Search account requests"
            placeholder="Search name, email, or ID..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        {error && (
          <div className="inline-error approval-error" role="alert">
            {error}
            <button className="button button-outline" type="button" onClick={retryLoading}>
              Retry
            </button>
          </div>
        )}
        {loading ? (
          <p className="empty-state">Loading account requests…</p>
        ) : error && requests.length === 0 ? null : (
          visibleRequests.length === 0 ? (
          <div className="empty-state">
            <h3>{searchTerm ? 'No matching requests' : 'No account requests'}</h3>
            <p>{searchTerm ? 'Try a different name, email, or ID.' : 'New sign-up requests will appear here.'}</p>
          </div>
          ) : (
          <div className="approval-table-wrap">
            <table className="approval-table">
              <thead>
                <tr>
                  <th scope="col">Name</th>
                  <th scope="col">Email ID</th>
                  <th scope="col">Student ID</th>
                  <th scope="col">Teacher ID</th>
                  <th scope="col">Status</th>
                  <th scope="col">Decision</th>
                </tr>
              </thead>
              <tbody>
                {visibleRequests.map((request) => {
                  const initials = request.name.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()
                  const badgeClass = request.status === 'pending'
                    ? 'badge-warn'
                    : request.status === 'approved'
                      ? 'badge-good'
                      : 'badge-bad'
                  return (
                    <tr key={request.request_id}>
                      <td>
                        <span className="approval-name">
                          <span className="approval-avatar" aria-hidden="true">{initials}</span>
                          <span>{request.name}</span>
                        </span>
                      </td>
                      <td>{request.email}</td>
                      <td>{request.student_id || '—'}</td>
                      <td>{request.teacher_id || '—'}</td>
                      <td><span className={`badge ${badgeClass}`}><span />{request.status}</span></td>
                      <td>
                        {request.status === 'pending' ? (
                          <span className="approval-actions">
                            <button
                              className="button button-primary"
                              type="button"
                              disabled={busyRequestId !== ''}
                              onClick={() => void decide(request.request_id, 'approve')}
                            >
                              {busyRequestId === request.request_id ? 'Working…' : '✓ Approve'}
                            </button>
                            <button
                              className="button button-outline"
                              type="button"
                              disabled={busyRequestId !== ''}
                              onClick={() => void decide(request.request_id, 'deny')}
                            >
                              × Deny
                            </button>
                          </span>
                        ) : (
                          <span className="approval-decision">
                            {request.status === 'approved' ? 'Access granted' : 'Request denied'}
                          </span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          )
        )}
      </section>
    </>
  )
}
