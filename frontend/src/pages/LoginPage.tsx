import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type { Role } from '../api'

export default function LoginPage({
  onSubmit,
  onSignUp,
  error,
  busy,
}: {
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  onSignUp: () => void
  error: string
  busy: boolean
}) {
  const [showPassword, setShowPassword] = useState(false)
  const [role, setRole] = useState<Role>('admin')
  const [showPasswordHelp, setShowPasswordHelp] = useState(false)
  const [resetEmail, setResetEmail] = useState('')
  const [resetEmailValidation, setResetEmailValidation] = useState<'idle' | 'valid' | 'invalid'>('idle')
  const [resetPassword, setResetPassword] = useState('')
  const [confirmResetPassword, setConfirmResetPassword] = useState('')
  const [showResetPassword, setShowResetPassword] = useState(false)
  const [showConfirmResetPassword, setShowConfirmResetPassword] = useState(false)
  const [resetFormMessage, setResetFormMessage] = useState('')
  const forgotPasswordButtonRef = useRef<HTMLButtonElement>(null)
  const passwordHelpCloseButtonRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!showPasswordHelp) return

    const forgotPasswordButton = forgotPasswordButtonRef.current
    passwordHelpCloseButtonRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setShowPasswordHelp(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('keydown', onKeyDown)
      forgotPasswordButton?.focus()
    }
  }, [showPasswordHelp])

  const openPasswordReset = () => {
    setResetEmail('')
    setResetEmailValidation('idle')
    setResetPassword('')
    setConfirmResetPassword('')
    setShowResetPassword(false)
    setShowConfirmResetPassword(false)
    setResetFormMessage('')
    setShowPasswordHelp(true)
  }

  const onPasswordResetSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (resetPassword !== confirmResetPassword) {
      setResetFormMessage('The passwords do not match.')
      return
    }
    setResetFormMessage('Password reset is not connected yet. No password was changed.')
  }

  return (
    <main className="login-screen">
      <section className="login-main" aria-label="Sign in">
        <div className="login-brand brand">
          <span className="brand-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none">
              <rect x="5" y="4" width="11" height="15" rx="2" stroke="currentColor" strokeWidth="1.7" />
              <path d="M9 8h6M9 11h6M9 14h3M16 8l3 2v10H8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <span><strong>ScholarVault</strong><small>Campus Knowledge &amp; AI Assistant</small></span>
        </div>
        <section className="login-card">
          <h1>Sign in to workspace</h1>
          <p>Choose your role to enter the RAG console or AI assistant.</p>
          <div className="login-role-selector" role="group" aria-label="Choose your role">
            <button
              className={role === 'admin' ? 'selected' : ''}
              type="button"
              aria-pressed={role === 'admin'}
              onClick={() => setRole('admin')}
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <rect x="5" y="4" width="11" height="15" rx="2" stroke="currentColor" strokeWidth="1.7" />
                <path d="M9 8h6M9 11h6M16 8l3 2v10H8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              Admin
            </button>
            <button
              className={role === 'employee' ? 'selected' : ''}
              type="button"
              aria-pressed={role === 'employee'}
              onClick={() => setRole('employee')}
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <path d="m3 9 9-5 9 5-9 5-9-5Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
                <path d="M7 11v5c3 2.5 7 2.5 10 0v-5m5-2v6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              Student
            </button>
          </div>
          <p className="login-role-description">
            {role === 'admin'
              ? 'Access Documents Upload, System Health Check, RAG Ingestion, and AI Assistant.'
              : 'Access your Personal Study Hub, University AI Assistant, and Help & Support.'}
          </p>
          <form onSubmit={onSubmit}>
            <input type="hidden" name="role" value={role} />
            <label htmlFor="email">Work email</label>
            <div className="login-field">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <rect x="3.5" y="5.5" width="17" height="13" rx="2" stroke="currentColor" strokeWidth="1.6" />
                <path d="m5 7 7 5 7-5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <input id="email" name="email" type="email" autoComplete="username" autoCapitalize="none" spellCheck={false} placeholder="you@school.edu" required maxLength={254} />
            </div>
            <div className="login-password-heading">
              <label htmlFor="password">Password</label>
              <button
                ref={forgotPasswordButtonRef}
                className="forgot-password-link"
                type="button"
                onClick={openPasswordReset}
              >
                Forgot password?
              </button>
            </div>
            <div className="login-field">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <rect x="5" y="10" width="14" height="10" rx="2" stroke="currentColor" strokeWidth="1.6" />
                <path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v2" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
              </svg>
              <input id="password" name="password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" placeholder="Enter your password" required />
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
            {error && <p className="form-error" role="alert">{error}</p>}
            <div className="login-session-note">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <path d="M12 3 19 6v5c0 4.6-2.9 8-7 10-4.1-2-7-5.4-7-10V6l7-3Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
                <path d="m9 12 2 2 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span>Secure sign-in · Session lasts up to 8 hours</span>
            </div>
            <button className="button button-primary full-width" type="submit" disabled={busy}>
              {busy ? 'Signing in…' : `Sign in as ${role === 'admin' ? 'Admin' : 'Student'}`}
              <span aria-hidden="true">→</span>
            </button>
          </form>
          <p className="login-note">Access is provisioned by your administrator.</p>
          <div className="auth-footer">
            <span>New to ScholarVault?</span>
            <button className="button button-outline" type="button" onClick={onSignUp}>Sign up</button>
          </div>
        </section>
      </section>
      <aside className="login-hero" aria-label="Campus AI Study Companion">
        <img
          className="login-hero-art"
          src="/login-hero-art.webp"
          alt="Books, a graduation cap, and an AI learning tablet connected in a knowledge network"
        />
        <div className="login-hero-copy">
          <span className="login-hero-badge"><span aria-hidden="true">✧</span> Campus AI Study Companion</span>
          <h2>Turn course documents into an interactive 1-to-1 learning assistant.</h2>
          <p>Upload curriculum .txt and .docx files, index via hybrid search, and empower educators and staff.</p>
        </div>
      </aside>
      {showPasswordHelp && (
        <div className="login-help-backdrop">
          <section className="login-help-dialog" role="dialog" aria-modal="true" aria-labelledby="password-help-title">
            <header className="reset-dialog-header">
              <span className="reset-dialog-icon" aria-hidden="true">↻</span>
              <div className="reset-dialog-heading">
                <h2 id="password-help-title">Reset password</h2>
                <p>Enter your email ID and set a new strong password.</p>
              </div>
              <button
                ref={passwordHelpCloseButtonRef}
                className="reset-dialog-close"
                type="button"
                aria-label="Close password reset"
                onClick={() => setShowPasswordHelp(false)}
              >
                ×
              </button>
            </header>
            <form className="reset-form" onSubmit={onPasswordResetSubmit}>
              <label htmlFor="reset-email">Email ID</label>
              <div className="login-field">
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                  <rect x="3.5" y="5.5" width="17" height="13" rx="2" stroke="currentColor" strokeWidth="1.6" />
                  <path d="m5 7 7 5 7-5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                <input
                  id="reset-email"
                  name="resetEmail"
                  type="email"
                  autoComplete="email"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder="you@school.edu"
                  required
                  maxLength={254}
                  value={resetEmail}
                  aria-describedby="reset-email-feedback"
                  onChange={(event) => {
                    setResetEmail(event.target.value)
                    setResetEmailValidation('idle')
                    setResetFormMessage('')
                  }}
                  onBlur={(event) => {
                    const email = event.currentTarget.value.trim()
                    setResetEmail(email)
                    setResetEmailValidation(email && event.currentTarget.validity.valid ? 'valid' : 'invalid')
                  }}
                />
              </div>
              <p
                id="reset-email-feedback"
                className={`reset-email-feedback ${resetEmailValidation}`}
                aria-live="polite"
              >
                {resetEmailValidation === 'invalid' && 'Enter a valid email address.'}
                {resetEmailValidation === 'valid' && 'Email format looks valid.'}
              </p>

              <label htmlFor="reset-password">New password</label>
              <div className="login-field">
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                  <rect x="5" y="10" width="14" height="10" rx="2" stroke="currentColor" strokeWidth="1.6" />
                  <path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v2" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                </svg>
                <input
                  id="reset-password"
                  name="newPassword"
                  type={showResetPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  placeholder="Create a strong password"
                  required
                  minLength={12}
                  maxLength={1024}
                  value={resetPassword}
                  onChange={(event) => {
                    setResetPassword(event.target.value)
                    setResetFormMessage('')
                  }}
                />
                <button
                  className="password-visibility"
                  type="button"
                  aria-label={showResetPassword ? 'Hide new password' : 'Show new password'}
                  aria-pressed={showResetPassword}
                  onClick={() => setShowResetPassword((visible) => !visible)}
                >
                  <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                    <path d="M2.5 12s3.2-6 9.5-6 9.5 6 9.5 6-3.2 6-9.5 6-9.5-6-9.5-6Z" stroke="currentColor" strokeWidth="1.6" />
                    <circle cx="12" cy="12" r="2.5" stroke="currentColor" strokeWidth="1.6" />
                  </svg>
                </button>
              </div>
              <section className="reset-password-guidance" aria-label="Password requirements">
                <strong><span aria-hidden="true">♢</span> Password requirements</strong>
                <ul>
                  <li>At least 12 characters</li>
                  <li>Uppercase and lowercase</li>
                  <li>At least one number</li>
                  <li>At least one symbol</li>
                </ul>
              </section>

              <label htmlFor="confirm-reset-password">Confirm password</label>
              <div className="login-field">
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                  <rect x="5" y="10" width="14" height="10" rx="2" stroke="currentColor" strokeWidth="1.6" />
                  <path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v2" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                </svg>
                <input
                  id="confirm-reset-password"
                  name="confirmPassword"
                  type={showConfirmResetPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  placeholder="Re-enter your new password"
                  required
                  minLength={12}
                  maxLength={1024}
                  value={confirmResetPassword}
                  onChange={(event) => {
                    setConfirmResetPassword(event.target.value)
                    setResetFormMessage('')
                  }}
                />
                <button
                  className="password-visibility"
                  type="button"
                  aria-label={showConfirmResetPassword ? 'Hide confirmation password' : 'Show confirmation password'}
                  aria-pressed={showConfirmResetPassword}
                  onClick={() => setShowConfirmResetPassword((visible) => !visible)}
                >
                  <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                    <path d="M2.5 12s3.2-6 9.5-6 9.5 6 9.5 6-3.2 6-9.5 6-9.5-6-9.5-6Z" stroke="currentColor" strokeWidth="1.6" />
                    <circle cx="12" cy="12" r="2.5" stroke="currentColor" strokeWidth="1.6" />
                  </svg>
                </button>
              </div>
              {resetFormMessage && <p className="reset-form-message" role="status">{resetFormMessage}</p>}
              <button className="button button-primary full-width reset-submit" type="submit">Submit</button>
            </form>
          </section>
        </div>
      )}
    </main>
  )
}
