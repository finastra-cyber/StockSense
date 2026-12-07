import { useState } from 'react'
import api from '../services/api.js'
import { Link } from 'react-router-dom'
import AuthChart from '../components/AuthChart.jsx'
import { useDocTitle } from '../hooks/useDocTitle.js'
import './Auth.css'

export default function ForgotPassword() {
  useDocTitle('Forgot Password')
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token'))
  const [message, notify] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    const value = new FormData(event.currentTarget).get('value')
    setBusy(true)
    try {
      const result = token
        ? await api.post('/api/auth/reset-password', { token, new_password: value })
        : await api.post('/api/auth/forgot-password', { email: value.trim() })
      notify(result.data.message)
    } catch (error) {
      notify(error.response?.data?.detail || 'Unable to contact the server.')
    } finally { setBusy(false) }
  }
  return (
    <div className="auth">
      <div className="auth__panel">
        <AuthChart />
        <Link to="/" className="auth__brand">
          Fin<span className="accent">Astra</span><span style={{ color: 'var(--up)' }}>.</span>
        </Link>
        <div className="auth__quote">
          <p>"Every master was once a beginner who decided to learn."</p>
          <span>EDUCATIONAL USE ONLY · NOT FINANCIAL ADVICE</span>
        </div>
      </div>
      <div className="auth__form-side">
        <div className="auth__form-wrap">
          <Link to="/login" className="auth__back">← Back to login</Link>
          <h1>{token ? 'Choose a new password' : 'Forgot password?'}</h1>
          <form onSubmit={submit}>
            <label className="field">{token ? 'New password' : 'Account email'}
              <input name="value" required type={token ? 'password' : 'email'} minLength={token ? 8 : undefined} autoComplete={token ? 'new-password' : 'email'} />
            </label>
            <button disabled={busy} className="btn btn--primary">{token ? 'Save password' : 'Request reset link'}</button>
          </form>
          <p role="status">{message}</p>
        </div>
      </div>
    </div>
  )
}
