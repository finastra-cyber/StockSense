import { Link } from 'react-router-dom'
import AuthChart from '../components/AuthChart.jsx'
import { useDocTitle } from '../hooks/useDocTitle.js'
import './Auth.css'

export default function ForgotPassword() {
  useDocTitle('Forgot Password')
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
          <h1>Forgot password?</h1>
          <p className="auth__sub">
            Password reset emails are unavailable in this demo. Return to login to try your password again.
          </p>
        </div>
      </div>
    </div>
  )
}
