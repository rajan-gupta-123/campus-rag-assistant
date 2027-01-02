import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from './api'
import type { HubScope, User } from './api'
import {
  clearUserSessionStorage,
  getChatStorageKey,
  hasAnsweredTurn,
  hasFeedbackBeenAsked,
  loadChatHistory,
  markFeedbackAsked,
} from './chatSession'
import type { ChatTurn } from './chatSession'
import { FeedbackModal } from './components/FeedbackModal'
import AccountApprovalsPage from './pages/AccountApprovalsPage'
import AssistantPage from './pages/AssistantPage'
import DocumentsPage from './pages/DocumentsPage'
import FeedbackPage from './pages/FeedbackPage'
import HealthPage from './pages/HealthPage'
import HubSelectorPage from './pages/HubSelectorPage'
import IngestionPage from './pages/IngestionPage'
import LoginPage from './pages/LoginPage'
import SignupPage from './pages/SignupPage'
import SupportPage from './pages/SupportPage'
import './App.css'

type Page =
  | 'hub'
  | 'personal-documents'
  | 'personal-ingestion'
  | 'personal-assistant'
  | 'university-documents'
  | 'university-ingestion'
  | 'university-assistant'
  | 'health'
  | 'personal-support'
  | 'account-approvals'
  | 'feedback'
  | 'signup'

const pages: Page[] = [
  'hub',
  'personal-documents',
  'personal-ingestion',
  'personal-assistant',
  'university-documents',
  'university-ingestion',
  'university-assistant',
  'health',
  'personal-support',
  'account-approvals',
  'feedback',
  'signup',
]

function pageFromHash(): Page {
  const route = window.location.hash.replace('#/', '')
  return pages.includes(route as Page) ? route as Page : 'hub'
}

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [pendingApprovals, setPendingApprovals] = useState(0)
  const [sessionChecked, setSessionChecked] = useState(false)
  const [page, setPage] = useState<Page>(pageFromHash)
  const [loginError, setLoginError] = useState('')
  const [loginBusy, setLoginBusy] = useState(false)
  const [logoutBusy, setLogoutBusy] = useState(false)
  const [logoutFeedback, setLogoutFeedback] = useState<{ hub: HubScope; turns: ChatTurn[] } | null>(null)

  useEffect(() => {
    let active = true
    api.me().then(({ user: current }) => {
      if (active) setUser(current)
    }).catch(() => {
      if (active) setUser(null)
    }).finally(() => {
      if (active) setSessionChecked(true)
    })
    return () => { active = false }
  }, [])

  useEffect(() => {
    const onHashChange = () => setPage(pageFromHash())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  const navigate = useCallback((next: Page | 'login') => {
    const hash = next === 'login' ? '#/login' : `#/${next}`
    if (window.location.hash !== hash) window.location.hash = hash
    if (next !== 'login') setPage(next)
  }, [])

  const onLogin = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const role = form.get('role')
    if (role !== 'admin' && role !== 'employee') {
      setLoginError('Choose Admin or Student before signing in.')
      return
    }
    setLoginBusy(true)
    setLoginError('')
    try {
      const result = await api.login(String(form.get('email')).trim(), String(form.get('password')), role)
      setUser(result.user)
      navigate('hub')
    } catch (error) {
      setLoginError(error instanceof Error ? error.message : 'Sign in failed.')
    } finally {
      setLoginBusy(false)
    }
  }

  useEffect(() => {
    if (user?.role !== 'admin') return
    let active = true
    api.accountApprovals()
      .then(({ requests }) => {
        if (active) {
          setPendingApprovals(requests.filter((item) => item.status === 'pending').length)
        }
      })
      .catch(() => {
        // Ignore badge fetch errors; the approvals page surfaces errors directly.
      })
    return () => { active = false }
  }, [user, page])

  const performLogout = async () => {
    setLogoutFeedback(null)
    setLogoutBusy(true)
    try {
      await api.logout()
    } finally {
      clearUserSessionStorage()
      setUser(null)
      setPendingApprovals(0)
      setLogoutBusy(false)
      navigate('login')
    }
  }

  const onLogout = () => {
    if (user) {
      const candidateHubs: HubScope[] = page === 'university-assistant'
        ? ['university', 'personal']
        : ['personal', 'university']
      for (const candidateHub of candidateHubs) {
        if (hasFeedbackBeenAsked(user.id, candidateHub)) continue
        const turns = loadChatHistory(getChatStorageKey(user.id, candidateHub))
        if (hasAnsweredTurn(turns)) {
          setLogoutFeedback({ hub: candidateHub, turns })
          return
        }
      }
    }
    void performLogout()
  }

  if (!sessionChecked) {
    return <main className="loading-screen" aria-live="polite">Checking your session…</main>
  }

  if (!user || window.location.hash === '#/login') {
    if (!user && window.location.hash === '#/signup') {
      return <SignupPage onSignIn={() => navigate('login')} />
    }
    return <LoginPage onSubmit={onLogin} error={loginError} busy={loginBusy} onSignUp={() => navigate('signup')} />
  }

  const admin = user.role === 'admin'
  const allowedPages: Page[] = admin
    ? pages
    : [
        'hub',
        'personal-documents',
        'personal-ingestion',
        'personal-assistant',
        'university-assistant',
        'personal-support',
      ]
  const activePage = allowedPages.includes(page) ? page : 'hub'

  const logoutFeedbackModal = logoutFeedback && (
    <FeedbackModal
      hub={logoutFeedback.hub}
      trigger="logout"
      turns={logoutFeedback.turns}
      onClose={() => setLogoutFeedback(null)}
      onSkip={() => {
        markFeedbackAsked(user.id, logoutFeedback.hub, true)
        void performLogout()
      }}
      onSubmitted={() => {
        markFeedbackAsked(user.id, logoutFeedback.hub, true)
        void performLogout()
      }}
    />
  )

  if (activePage === 'hub') {
    return (
      <>
        <HubSelectorPage user={user} onSignOut={onLogout} signingOut={logoutBusy} />
        {logoutFeedbackModal}
      </>
    )
  }

  const personalHub = activePage.startsWith('personal-') || activePage === 'account-approvals' || activePage === 'feedback'
  const navigation: { id: Page; label: string; icon: string }[] = personalHub
    ? [
        { id: 'personal-documents', label: 'Personal Study Hub', icon: '⇧' },
        { id: 'personal-ingestion', label: 'RAG Ingestion', icon: '⌘' },
        { id: 'personal-assistant', label: 'AI Assistant', icon: '▣' },
        ...(admin
          ? [
              { id: 'health' as Page, label: 'System Health', icon: '⌁' },
              { id: 'account-approvals' as Page, label: 'Account Approvals', icon: '✓' },
              { id: 'feedback' as Page, label: 'Feedback', icon: '★' },
            ]
          : [{ id: 'personal-support' as Page, label: 'Help & Support', icon: '◉' }]),
      ]
    : admin
      ? [
          { id: 'university-documents', label: 'Documents Upload', icon: '⇧' },
          { id: 'health', label: 'System Health', icon: '⌁' },
          { id: 'university-ingestion', label: 'RAG Ingestion', icon: '⌘' },
          { id: 'university-assistant', label: 'AI Assistant', icon: '▣' },
          { id: 'account-approvals', label: 'Account Approvals', icon: '✓' },
          { id: 'feedback', label: 'Feedback', icon: '★' },
        ]
      : [
          { id: 'university-assistant', label: 'AI Assistant', icon: '▣' },
        ]

  const activeHub = personalHub ? 'personal' : 'university'
  const canManageUniversity = admin && activeHub === 'university'

  return (
    <div className="workspace">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-icon" aria-hidden="true">▤</span>
          <span><strong>ScholarVault</strong><small>{admin ? 'Admin Console' : 'Student Portal'}</small></span>
        </div>
        <nav className="primary-nav" aria-label="Main navigation">
          {navigation.map((item) => (
            <button
              className={`nav-link ${activePage === item.id ? 'selected' : ''}`}
              key={item.id}
              onClick={() => navigate(item.id)}
            >
              <span className="nav-icon" aria-hidden="true">{item.icon}</span>
              <span>{item.label}</span>
              {item.id === 'account-approvals' && pendingApprovals > 0 && (
                <span className="nav-badge" aria-label={`${pendingApprovals} pending`}>
                  {pendingApprovals > 99 ? '99+' : pendingApprovals}
                </span>
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-user">
          <div className="avatar" aria-hidden="true">
            {user.name.split(' ').map((part) => part[0]).slice(0, 2).join('').toUpperCase()}
          </div>
          <span className="user-label">
            <strong>{user.name}</strong>
            <small>{admin ? 'Administrator' : user.account_type === 'teacher' ? 'Teacher' : 'Student'}</small>
          </span>
          <button
            className="logout-button"
            onClick={() => void onLogout()}
            disabled={logoutBusy}
            aria-label="Sign out"
          >
            ↪
          </button>
        </div>
      </aside>
      <main className="main-content">
        {activePage === 'personal-assistant' && (
          <AssistantPage key={`${user.id}:personal`} hub="personal" userId={user.id} userName={user.name} />
        )}
        {activePage === 'university-assistant' && (
          <AssistantPage key={`${user.id}:university`} hub="university" userId={user.id} userName={user.name} />
        )}
        {activePage === 'account-approvals' && admin && (
          <AccountApprovalsPage onPendingCountChange={setPendingApprovals} />
        )}
        {activePage === 'feedback' && admin && <FeedbackPage />}
        {activePage === 'personal-documents' && (
          <DocumentsPage
            key={`${user.id}:personal-documents`}
            hub="personal"
            userId={user.id}
            canDelete
            onNavigateToIngestion={() => navigate('personal-ingestion')}
          />
        )}
        {activePage === 'university-documents' && admin && (
          <DocumentsPage
            key={`${user.id}:university-documents`}
            hub="university"
            userId={user.id}
            canDelete
            onNavigateToIngestion={() => navigate('university-ingestion')}
          />
        )}
        {activePage === 'personal-ingestion' && <IngestionPage hub="personal" />}
        {activePage === 'university-ingestion' && canManageUniversity && <IngestionPage hub="university" />}
        {activePage === 'health' && admin && <HealthPage />}
        {activePage === 'personal-support' && <SupportPage />}
      </main>
      {logoutFeedbackModal}
    </div>
  )
}
