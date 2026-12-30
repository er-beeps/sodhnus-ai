import { Navigate, Route, Routes } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { api } from './lib/api'
import { useAppStore } from './store/useAppStore'
import { LoginPage } from './pages/LoginPage'
import { WorkspacePage } from './pages/WorkspacePage'
import { Background } from './components/Background'

function ProtectedRoute({ children }: { children: JSX.Element }) {
  const user = useAppStore((s) => s.user)
  const setUser = useAppStore((s) => s.setUser)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let mounted = true
    api.me()
      .then((u) => { if (mounted) setUser(u) })
      .catch(() => { if (mounted) setUser(null) })
      .finally(() => { if (mounted) setLoading(false) })
    return () => { mounted = false }
  }, [setUser])

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-cyan">
        <div className="glass rounded-2xl px-6 py-4 shadow-glow">Initializing Sodhnus AI...</div>
      </div>
    )
  }
  if (!user) return <Navigate to="/login" replace />
  return children
}

export default function App() {
  return (
    <>
      <Background />
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/app" element={<ProtectedRoute><WorkspacePage /></ProtectedRoute>} />
        <Route path="*" element={<Navigate to="/app" replace />} />
      </Routes>
    </>
  )
}
