import type { User } from '../api'

export default function HubSelectorPage({
  user,
  onSignOut,
  signingOut,
}: {
  user: User
  onSignOut: () => void
  signingOut: boolean
}) {
  const initials = user.name
    .split(' ')
    .map((part) => part[0])
    .slice(0, 2)
    .join('')
    .toUpperCase()
  const roleLabel = user.role === 'admin'
    ? 'Administrator'
    : user.account_type === 'teacher'
      ? 'Teacher'
      : 'Student'

  return (
    <main className="hub-screen">
      <header className="hub-header">
        <div className="hub-brand brand">
          <span className="brand-icon" aria-hidden="true">▤</span>
          <span><strong>ScholarVault</strong><small>Campus Knowledge &amp; AI Assistant</small></span>
        </div>
        <div className="hub-header-actions">
          <span className="hub-user-pill">
            <span className="hub-avatar" aria-hidden="true">{initials}</span>
            <span>{user.name} · {roleLabel}</span>
          </span>
          <button className="button button-outline hub-signout" onClick={onSignOut} disabled={signingOut}>
            <span aria-hidden="true">↪</span>
            {signingOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </header>
      <section className="hub-content">
        <PageIntro />
        <div className="hub-cards">
          <a className="hub-card" href="#/personal-documents">
            <span className="hub-card-top">
              <span className="hub-card-icon" aria-hidden="true">▱</span>
              <span className="hub-card-badge"><span aria-hidden="true">◉</span> Private to you</span>
            </span>
            <span className="hub-card-title">Personal Study Hub</span>
            <span className="hub-card-description">
              Upload lecture notes, lab reports, and study materials. Only you can browse or ask questions about these files.
            </span>
            <span className="hub-card-footer">
              <span>Your private study library</span>
              <span className="button button-primary">Open Personal Hub <span aria-hidden="true">→</span></span>
            </span>
          </a>
          <a className="hub-card" href="#/university-assistant">
            <span className="hub-card-top">
              <span className="hub-card-icon" aria-hidden="true">⌂</span>
              <span className="hub-card-badge hub-card-badge-muted"><span aria-hidden="true">✧</span> Campus-wide</span>
            </span>
            <span className="hub-card-title">General / University Data Centre Hub</span>
            <span className="hub-card-description">
              Search indexed university materials and ask the AI assistant questions grounded in verified documents.
            </span>
            <span className="hub-card-footer">
              <span>Powered by indexed documents</span>
              <span className="button button-outline">Open University Hub <span aria-hidden="true">→</span></span>
            </span>
          </a>
        </div>
        <p className="hub-notice">
          <span aria-hidden="true">↔</span>
          Personal Study Hub files stay private to your account. The University Hub uses a separate shared collection.
        </p>
      </section>
    </main>
  )
}

function PageIntro() {
  return (
    <div className="hub-intro">
      <h1>Choose your study workspace</h1>
      <p>Select a knowledge hub to upload study materials or search verified university documents with the RAG assistant.</p>
    </div>
  )
}
