import React, { useState } from 'react';
import { supabase } from './supabaseClient';

export default function AuthPage() {
  const [mode, setMode] = useState('login'); // 'login' | 'signup'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const handleEmailAuth = async (e) => {
    e.preventDefault();
    setError('');
    setMessage('');

    if (mode === 'signup' && password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }

    setLoading(true);
    try {
      if (mode === 'signup') {
        const { error } = await supabase.auth.signUp({ email, password });
        if (error) throw error;
        setMessage('Account created! Check your email to confirm, then log in.');
        setMode('login');
      } else {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) throw error;
        // main.jsx listener will pick up the session change
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={styles.container}>
      <div style={styles.card}>
        {/* Logo / Title */}
        <div style={styles.header}>
          <span style={styles.logo}>✦</span>
          <h1 style={styles.title}>GrantMatch</h1>
          <p style={styles.subtitle}>
            {mode === 'login' ? 'Sign in to your account' : 'Create a new account'}
          </p>
        </div>

        {/* Error / Success messages */}
        {error && <div style={styles.error}>{error}</div>}
        {message && <div style={styles.success}>{message}</div>}

        {/* Email / Password form */}
        <form onSubmit={handleEmailAuth} style={styles.form}>
          <label style={styles.label}>Email</label>
          <input
            type="email"
            value={email}
            onChange={e => setEmail(e.target.value)}
            placeholder="you@example.com"
            required
            style={styles.input}
          />

          <label style={styles.label}>Password</label>
          <input
            type="password"
            value={password}
            onChange={e => setPassword(e.target.value)}
            placeholder="••••••••"
            required
            style={styles.input}
          />

          {mode === 'signup' && (
            <>
              <label style={styles.label}>Confirm Password</label>
              <input
                type="password"
                value={confirmPassword}
                onChange={e => setConfirmPassword(e.target.value)}
                placeholder="••••••••"
                required
                style={styles.input}
              />
            </>
          )}

          <button type="submit" style={styles.submitBtn} disabled={loading}>
            {loading ? 'Please wait…' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        {/* Toggle mode */}
        <p style={styles.toggleText}>
          {mode === 'login' ? "Don't have an account? " : 'Already have an account? '}
          <button
            onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setError(''); setMessage(''); }}
            style={styles.toggleLink}
          >
            {mode === 'login' ? 'Sign up' : 'Sign in'}
          </button>
        </p>
      </div>
    </div>
  );
}

const styles = {
  container: {
    minHeight: '100vh',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    background: 'linear-gradient(135deg, #f5f3ff 0%, #ede9fe 100%)',
    padding: '1rem',
  },
  card: {
    background: '#fff',
    borderRadius: '1rem',
    boxShadow: '0 20px 40px rgba(0,0,0,0.1)',
    padding: '2.5rem 2rem',
    width: '100%',
    maxWidth: '400px',
  },
  header: {
    textAlign: 'center',
    marginBottom: '1.75rem',
  },
  logo: {
    fontSize: '2rem',
    color: '#aa3bff',
  },
  title: {
    fontSize: '1.5rem',
    fontWeight: '700',
    color: '#08060d',
    margin: '0.25rem 0 0.25rem',
  },
  subtitle: {
    fontSize: '0.9rem',
    color: '#6b6375',
    margin: 0,
  },
  error: {
    background: '#fff0f0',
    border: '1px solid #fecaca',
    color: '#dc2626',
    borderRadius: '0.5rem',
    padding: '0.6rem 0.85rem',
    fontSize: '0.85rem',
    marginBottom: '1rem',
  },
  success: {
    background: '#f0fdf4',
    border: '1px solid #bbf7d0',
    color: '#16a34a',
    borderRadius: '0.5rem',
    padding: '0.6rem 0.85rem',
    fontSize: '0.85rem',
    marginBottom: '1rem',
  },
  googleBtn: {
    width: '100%',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '0.65rem 1rem',
    border: '1px solid #e5e4e7',
    borderRadius: '0.5rem',
    background: '#fff',
    cursor: 'pointer',
    fontSize: '0.9rem',
    fontWeight: '500',
    color: '#08060d',
    transition: 'background 0.15s',
  },
  divider: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.75rem',
    margin: '1.25rem 0',
  },
  dividerLine: {
    flex: 1,
    height: '1px',
    background: '#e5e4e7',
  },
  dividerText: {
    fontSize: '0.8rem',
    color: '#6b6375',
  },
  form: {
    display: 'flex',
    flexDirection: 'column',
    gap: '0.5rem',
  },
  label: {
    fontSize: '0.85rem',
    fontWeight: '500',
    color: '#08060d',
    marginBottom: '0.1rem',
  },
  input: {
    padding: '0.6rem 0.85rem',
    border: '1px solid #e5e4e7',
    borderRadius: '0.5rem',
    fontSize: '0.9rem',
    outline: 'none',
    marginBottom: '0.5rem',
    width: '100%',
    boxSizing: 'border-box',
  },
  submitBtn: {
    marginTop: '0.5rem',
    padding: '0.7rem',
    background: '#aa3bff',
    color: '#fff',
    border: 'none',
    borderRadius: '0.5rem',
    fontSize: '0.95rem',
    fontWeight: '600',
    cursor: 'pointer',
    transition: 'opacity 0.15s',
  },
  toggleText: {
    textAlign: 'center',
    fontSize: '0.85rem',
    color: '#6b6375',
    marginTop: '1.25rem',
    marginBottom: 0,
  },
  toggleLink: {
    background: 'none',
    border: 'none',
    color: '#aa3bff',
    cursor: 'pointer',
    fontWeight: '600',
    fontSize: '0.85rem',
    padding: 0,
  },
};