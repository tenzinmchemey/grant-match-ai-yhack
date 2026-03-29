import { StrictMode, useState, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import AuthPage from './AuthPage.jsx'
import Dashboard from './Dashboard.jsx'
import { supabase } from './supabaseClient.js'

export function Root() {
  const [session, setSession] = useState(undefined) // undefined = loading
  const [page, setPage] = useState('app') // 'app' | 'dashboard'

  useEffect(() => {
    // Get initial session
    supabase.auth.getSession().then(({ data: { session } }) => {
      setSession(session)
    })

    // Listen for login/logout
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setSession(session)
    })

    return () => subscription.unsubscribe()
  }, [])

  if (session === undefined) {
    // Still loading — show nothing (or a spinner)
    return null
  }

  if (!session) {
    return <AuthPage />
  }

  if (page === 'dashboard') {
    return <Dashboard session={session} onNavigate={setPage} />
  }

  return <App session={session} onNavigate={setPage} />
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
