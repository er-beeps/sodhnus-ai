export type User = {
  id: string
  name: string | null
  email: string
  avatar_url: string | null
}

export type DocumentItem = {
  id: string
  filename: string
  mime_type: string
  size_bytes: number
  status: string
  error: string | null
  page_count: number | null
  summary: string | null
  created_at: string
}

export type ChatItem = {
  id: string
  title: string
  created_at: string
  document_ids: string[]
}

export type Citation = {
  id: number
  document_id: string
  page?: number | null
  slide?: number | null
  sheet?: string | null
  start_ts?: number | null
  snippet?: string
  score?: number
}

export type MessageItem = {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations_json: Citation[] | null
  created_at: string
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    credentials: 'include',
    headers: {
      ...(init.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init.headers || {}),
    },
    ...init,
  })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const data = await res.json()
      detail = data.detail || detail
    } catch {}
    throw new Error(detail)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const api = {
  me: () => request<User>('/api/auth/me'),
  login: (email: string, password: string) =>
    request<User>('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (name: string, email: string, password: string) =>
    request<User>('/api/auth/register', { method: 'POST', body: JSON.stringify({ name, email, password }) }),
  logout: () => request<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),

  listDocuments: () => request<DocumentItem[]>('/api/documents'),
  uploadDocument: (file: File, onProgress?: (percent: number) => void) => {
    const fd = new FormData()
    fd.append('file', file)
    return new Promise<DocumentItem>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', '/api/documents')
      xhr.withCredentials = true
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100))
      }
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try { resolve(JSON.parse(xhr.responseText) as DocumentItem) }
          catch { reject(new Error('Invalid upload response')) }
        } else {
          try {
            const data = JSON.parse(xhr.responseText)
            reject(new Error(data.detail || `Upload failed (${xhr.status})`))
          } catch {
            reject(new Error(`Upload failed (${xhr.status})`))
          }
        }
      }
      xhr.onerror = () => reject(new Error('Upload failed'))
      xhr.send(fd)
    })
  },
  deleteDocument: (id: string) => request<{ ok: boolean }>(`/api/documents/${id}`, { method: 'DELETE' }),
  retryDocument: (id: string) => request<DocumentItem>(`/api/documents/${id}/retry`, { method: 'POST' }),

  listChats: () => request<ChatItem[]>('/api/chats'),
  createChat: (document_ids: string[], title?: string) =>
    request<ChatItem>('/api/chats', { method: 'POST', body: JSON.stringify({ document_ids, title }) }),
  listMessages: (chatId: string) => request<MessageItem[]>(`/api/chats/${chatId}/messages`),
  deleteChat: (chatId: string) => request<{ ok: boolean }>(`/api/chats/${chatId}`, { method: 'DELETE' }),
}

export type StreamHandlers = {
  onToken: (text: string) => void
  onCitations: (citations: Citation[]) => void
  onDone: () => void
  onError: (message: string) => void
}

export async function streamAsk(chatId: string, question: string, handlers: StreamHandlers) {
  const res = await fetch(`/api/chats/${chatId}/messages`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })
  if (!res.ok || !res.body) {
    let detail = `Request failed (${res.status})`
    try {
      const data = await res.json()
      detail = data.detail || detail
    } catch {}
    handlers.onError(detail)
    return
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let eventName = 'message'
  let finished = false
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const part of parts) {
      const lines = part.split('\n')
      let data = ''
      for (const line of lines) {
        if (line.startsWith('event:')) eventName = line.slice(6).trim()
        else if (line.startsWith('data:')) data += line.slice(5).trim()
      }
      if (!data) continue
      try {
        const payload = JSON.parse(data)
        if (eventName === 'token') handlers.onToken(payload.text || '')
        else if (eventName === 'citations') handlers.onCitations(payload || [])
        else if (eventName === 'error') { handlers.onError(payload.message || 'Stream error'); finished = true }
        else if (eventName === 'done') { handlers.onDone(); finished = true }
      } catch {
        // ignore malformed chunk
      }
    }
  }
  if (!finished) handlers.onDone()
}
