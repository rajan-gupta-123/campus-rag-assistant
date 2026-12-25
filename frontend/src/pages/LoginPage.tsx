import { useState } from 'react'
import type { FormEvent } from 'react'

export default function LoginPage({
  onSubmit,
  error,
  busy,
}: {
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  error: string
  busy: boolean
}) {
  const [showPassword, setShowPassword] = useState(false)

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
          <p>Use your campus account to access your knowledge workspace.</p>
          <form onSubmit={onSubmit}>
            <label htmlFor="email">Work email</label>
            <div className="login-field">
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
                <rect x="3.5" y="5.5" width="17" height="13" rx="2" stroke="currentColor" strokeWidth="1.6" />
                <path d="m5 7 7 5 7-5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <input id="email" name="email" type="email" autoComplete="username" placeholder="you@school.edu" required maxLength={254} />
            </div>
            <div className="login-password-heading">
              <label htmlFor="password">Password</label>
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
              {busy ? 'Signing in…' : 'Sign in to workspace'}
              <span aria-hidden="true">→</span>
            </button>
          </form>
          <p className="login-note">Access is provisioned by your administrator.</p>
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
    </main>
  )
}
