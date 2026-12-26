import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { AccountType } from '../api'

export default function SignupPage({ onSignIn }: { onSignIn: () => void }) {
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmation, setShowConfirmation] = useState(false)
  const [accountType, setAccountType] = useState<AccountType>('student')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const createAccountButtonRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!showConfirmation) return

    const createAccountButton = createAccountButtonRef.current
    closeButtonRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setShowConfirmation(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('keydown', onKeyDown)
      createAccountButton?.focus()
    }
  }, [showConfirmation])

  const onCreateAccount = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const payload = {
      name: String(values.get('name')),
      email: String(values.get('email')).trim(),
      password: String(values.get('password')),
      account_type: accountType,
      ...(accountType === 'student'
        ? { student_id: String(values.get('studentId')) }
        : { teacher_id: String(values.get('teacherId')) }),
    }

    setError('')
    setSubmitting(true)
    try {
      await api.submitAccountRequest(payload)
      form.reset()
      setShowConfirmation(true)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not submit your account request.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="login-screen signup-screen">
      <aside className="login-hero" aria-label="Personal Study Hub">
        <img
          className="login-hero-art"
          src="/login-hero-art.webp"
          alt="Books, a graduation cap, and a learning tablet connected in a knowledge network"
        />
        <div className="login-hero-copy">
          <span className="login-hero-badge"><span aria-hidden="true">♧</span> Personal Study Hub</span>
          <h2>Build your own private study index in seconds.</h2>
          <p>Upload lecture notes, past papers, and syllabi to query your personal RAG workspace anytime.</p>
        </div>
      </aside>
      <section className="signup-main" aria-label="Create your account">
        <div className="login-brand brand">
          <span className="brand-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none">
              <rect x="5" y="4" width="11" height="15" rx="2" stroke="currentColor" strokeWidth="1.7" />
              <path d="M9 8h6M9 11h6M9 14h3M16 8l3 2v10H8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <span><strong>ScholarVault</strong><small>Campus Knowledge &amp; AI Assistant</small></span>
        </div>
        <section className="login-card signup-card">
          <h1>Create your account</h1>
          <p>Submit a request for a student or teacher account. An administrator must approve it before you can sign in.</p>
          <div className="signup-type-selector" role="group" aria-label="Choose account type">
            <button
              className={accountType === 'student' ? 'selected' : ''}
              type="button"
              aria-pressed={accountType === 'student'}
              onClick={() => setAccountType('student')}
            >
              Student
            </button>
            <button
              className={accountType === 'teacher' ? 'selected' : ''}
              type="button"
              aria-pressed={accountType === 'teacher'}
              onClick={() => setAccountType('teacher')}
            >
              Teacher
            </button>
          </div>
          <form onSubmit={onCreateAccount}>
            {error && <p className="form-error" role="alert">{error}</p>}
            <label htmlFor="signup-name">Name</label>
            <div className="login-field">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="8" r="3" stroke="currentColor" strokeWidth="1.6" />
                <path d="M5 20v-1a7 7 0 0 1 14 0v1H5Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
              </svg>
              <input id="signup-name" name="name" autoComplete="name" placeholder="Your name" required maxLength={120} />
            </div>
            <label htmlFor="signup-email">Email ID</label>
            <div className="login-field">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <rect x="3.5" y="5.5" width="17" height="13" rx="2" stroke="currentColor" strokeWidth="1.6" />
                <path d="m5 7 7 5 7-5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <input id="signup-email" name="email" type="email" autoComplete="email" autoCapitalize="none" spellCheck={false} placeholder="you@school.edu" required maxLength={254} />
            </div>
            <label htmlFor={accountType === 'student' ? 'student-id' : 'teacher-id'}>
              {accountType === 'student' ? 'Student ID number' : 'Teacher ID number'}
            </label>
            <div className="login-field">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <rect x="4" y="4" width="16" height="16" rx="2" stroke="currentColor" strokeWidth="1.6" />
                <circle cx="12" cy="10" r="2" stroke="currentColor" strokeWidth="1.5" />
                <path d="M8.5 16a3.5 3.5 0 0 1 7 0" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
              {accountType === 'student'
                ? <input id="student-id" name="studentId" placeholder="Enter your student ID" required maxLength={80} />
                : <input id="teacher-id" name="teacherId" placeholder="Enter your teacher ID" required maxLength={80} />}
            </div>
            <label htmlFor="signup-password">Password</label>
            <div className="login-field">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <rect x="5" y="10" width="14" height="10" rx="2" stroke="currentColor" strokeWidth="1.6" />
                <path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v2" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
              </svg>
              <input id="signup-password" name="password" type={showPassword ? 'text' : 'password'} autoComplete="new-password" placeholder="Create a password (12 characters minimum)" required minLength={12} maxLength={1024} />
              <button
                className="password-visibility"
                type="button"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                aria-pressed={showPassword}
                onClick={() => setShowPassword((visible) => !visible)}
              >
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                  <path d="M2.5 12s3.2-6 9.5-6 9.5 6 9.5 6-3.2 6-9.5 6-9.5-6-9.5-6Z" stroke="currentColor" strokeWidth="1.6" />
                  <circle cx="12" cy="12" r="2.5" stroke="currentColor" strokeWidth="1.6" />
                </svg>
              </button>
            </div>
            <button ref={createAccountButtonRef} className="button button-primary full-width" type="submit" disabled={submitting}>
              {submitting ? 'Submitting request…' : 'Create account'} <span aria-hidden="true">→</span>
            </button>
          </form>
          <div className="auth-footer">
            <span>Already have an account?</span>
            <button className="button button-outline" type="button" onClick={onSignIn}>Sign in</button>
          </div>
        </section>
      </section>
      {showConfirmation && (
        <div className="signup-modal-backdrop">
          <section className="signup-modal" role="dialog" aria-modal="true" aria-labelledby="signup-confirmation-title">
            <div className="signup-modal-icon" aria-hidden="true">✓</div>
            <h2 id="signup-confirmation-title">Request received</h2>
            <p>Your account request has been submitted to the administrator. Please wait for approval; you can sign in once your access is granted.</p>
            <button ref={closeButtonRef} className="button button-primary full-width" type="button" onClick={() => setShowConfirmation(false)}>
              Got it
            </button>
          </section>
        </div>
      )}
    </main>
  )
}
