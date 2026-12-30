import { useEffect, useMemo, useRef, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import { AnimatePresence, motion } from 'framer-motion'
import {
  FileText, Image as ImageIcon, Film, Table2, Plus, Send, LogOut,
  Trash2, MessageSquare, Sparkles, Loader2, FileUp, Bot, User as UserIcon, RotateCcw
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { api, streamAsk, type Citation, type MessageItem } from '../lib/api'
import { useAppStore } from '../store/useAppStore'

function fileIcon(mime: string) {
  if (mime.includes('image')) return <ImageIcon size={16} />
  if (mime.includes('video') || mime.includes('audio')) return <Film size={16} />
  if (mime.includes('sheet') || mime.includes('csv') || mime.includes('excel')) return <Table2 size={16} />
  return <FileText size={16} />
}

function statusColor(status: string) {
  if (status === 'ready') return 'text-emerald-400 bg-emerald-400/10 border-emerald-400/20'
  if (status === 'failed') return 'text-red-400 bg-red-400/10 border-red-400/20'
  if (status === 'queued') return 'text-slate-300 bg-white/5 border-white/10'
  return 'text-cyan bg-cyan/10 border-cyan/20'
}

function citationLabel(c: Citation) {
  if (c.page) return `p.${c.page}`
  if (c.slide) return `slide ${c.slide}`
  if (c.sheet) return c.sheet
  if (c.start_ts != null) {
    const m = Math.floor(c.start_ts / 60)
    const s = Math.floor(c.start_ts % 60).toString().padStart(2, '0')
    return `${m}:${s}`
  }
  return `#${c.id}`
}

export function WorkspacePage() {
  const user = useAppStore((s) => s.user)
  const setUser = useAppStore((s) => s.setUser)
  const documents = useAppStore((s) => s.documents)
  const setDocuments = useAppStore((s) => s.setDocuments)
  const chats = useAppStore((s) => s.chats)
  const setChats = useAppStore((s) => s.setChats)
  const activeChatId = useAppStore((s) => s.activeChatId)
  const setActiveChatId = useAppStore((s) => s.setActiveChatId)
  const selectedDocIds = useAppStore((s) => s.selectedDocIds)
  const toggleDocSelection = useAppStore((s) => s.toggleDocSelection)
  const setSelectedDocIds = useAppStore((s) => s.setSelectedDocIds)

  const [messages, setMessages] = useState<MessageItem[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<Record<string, { name: string; percent: number }>>({})
  const [statusMsg, setStatusMsg] = useState('')
  const [streamingText, setStreamingText] = useState('')
  const [streamingCitations, setStreamingCitations] = useState<Citation[]>([])
  const bottomRef = useRef<HTMLDivElement | null>(null)

  async function refreshAll() {
    const [docs, chs] = await Promise.all([api.listDocuments(), api.listChats()])
    setDocuments(docs)
    setChats(chs)
    if (!activeChatId && chs.length > 0) setActiveChatId(chs[0].id)
  }

  useEffect(() => { refreshAll().catch(() => {}) }, [])

  useEffect(() => {
    if (!activeChatId) { setMessages([]); return }
    api.listMessages(activeChatId).then(setMessages).catch(() => setMessages([]))
  }, [activeChatId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streamingText])

  useEffect(() => {
    const pending = documents.some((d) => !['ready', 'failed'].includes(d.status))
    if (!pending) return
    const t = setInterval(async () => {
      try { setDocuments(await api.listDocuments()) } catch {}
    }, 2500)
    return () => clearInterval(t)
  }, [documents, setDocuments])

  const onDrop = async (accepted: File[]) => {
    if (!accepted.length) return
    setUploading(true)
    setStatusMsg('')
    const initial: Record<string, { name: string; percent: number }> = {}
    accepted.forEach((f, i) => { initial[`${f.name}-${i}-${f.size}`] = { name: f.name, percent: 0 } })
    setUploadProgress(initial)
    try {
      await Promise.all(accepted.map(async (file, i) => {
        const key = `${file.name}-${i}-${file.size}`
        const doc = await api.uploadDocument(file, (percent) => {
          setUploadProgress((p) => ({ ...p, [key]: { ...p[key], percent } }))
        })
        setDocuments([doc, ...useAppStore.getState().documents])
        setSelectedDocIds([...useAppStore.getState().selectedDocIds, doc.id])
      }))
      setStatusMsg('Upload complete. Processing started.')
    } catch (e: any) {
      setStatusMsg(e.message || 'Upload failed')
    } finally {
      setUploading(false)
      setTimeout(() => setUploadProgress({}), 1200)
    }
  }

  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    onDrop,
    noClick: true,
    multiple: true,
    accept: {
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
      'application/vnd.openxmlformats-officedocument.presentationml.presentation': ['.pptx'],
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'text/csv': ['.csv'],
      'image/*': ['.png', '.jpg', '.jpeg', '.webp'],
      'video/*': ['.mp4', '.mov'],
      'audio/*': ['.mp3', '.wav', '.m4a'],
    },
  })

  const activeChat = useMemo(() => chats.find((c) => c.id === activeChatId) || null, [chats, activeChatId])

  async function startChat() {
    const readyIds = selectedDocIds.filter((id) => documents.find((d) => d.id === id && d.status === 'ready'))
    if (readyIds.length === 0) {
      setStatusMsg('Select at least one ready document to start chatting.')
      return
    }
    const docNames = documents.filter((d) => readyIds.includes(d.id)).map((d) => d.filename)
    const title = docNames.length === 1 ? `Chat: ${docNames[0].slice(0, 40)}` : `Chat: ${docNames.length} documents`
    const chat = await api.createChat(readyIds, title)
    setChats([chat, ...chats])
    setActiveChatId(chat.id)
    setMessages([])
  }

  async function handleSend() {
    const q = input.trim()
    if (!q || !activeChatId || sending) return
    setInput('')
    setSending(true)
    setStreamingText('')
    setStreamingCitations([])
    const optimistic: MessageItem = {
      id: `tmp-${Date.now()}`,
      role: 'user',
      content: q,
      citations_json: null,
      created_at: new Date().toISOString(),
    }
    setMessages((m) => [...m, optimistic])
    let acc = ''
    await streamAsk(activeChatId, q, {
      onToken: (t) => { acc += t; setStreamingText(acc) },
      onCitations: (c) => setStreamingCitations(c),
      onDone: async () => {
        const fresh = await api.listMessages(activeChatId)
        setMessages(fresh)
        setStreamingText('')
        setStreamingCitations([])
        setSending(false)
      },
      onError: (msg) => {
        setStreamingText('')
        setSending(false)
        setStatusMsg(msg)
      },
    })
  }

  async function handleLogout() {
    await api.logout().catch(() => {})
    setUser(null)
    window.location.href = '/login'
  }

  async function handleDeleteDoc(id: string) {
    await api.deleteDocument(id).catch(() => {})
    setDocuments(documents.filter((d) => d.id !== id))
    setSelectedDocIds(selectedDocIds.filter((x) => x !== id))
  }

  async function handleRetryDoc(id: string) {
    try {
      const doc = await api.retryDocument(id)
      setDocuments(useAppStore.getState().documents.map((d) => (d.id === id ? doc : d)))
      setStatusMsg(`Retry queued: ${doc.filename}`)
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : 'Retry failed')
    }
  }

  async function handleDeleteChat(id: string) {
    await api.deleteChat(id).catch(() => {})
    const next = chats.filter((c) => c.id !== id)
    setChats(next)
    if (activeChatId === id) setActiveChatId(next[0]?.id ?? null)
  }

  return (
    <div {...getRootProps()} className="relative flex min-h-screen flex-col">
      <input {...getInputProps()} />

      <header className="sticky top-0 z-20 border-b border-white/10 bg-base/70 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1600px] items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-cyan/30 bg-cyan/10 text-cyan shadow-glow">
              <span className="font-display font-bold">S</span>
            </div>
            <div>
              <div className="font-display text-lg font-bold tracking-tight text-white">Sodhnus AI</div>
              <div className="text-[11px] text-slate-400">Document intelligence workspace</div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-sm text-slate-200 sm:flex">
              {user?.avatar_url ? (
                <img src={user.avatar_url} alt="" className="h-6 w-6 rounded-full" />
              ) : (
                <div className="flex h-6 w-6 items-center justify-center rounded-full bg-violet/30 text-[10px] text-violet-200">
                  {(user?.name || user?.email || 'U').slice(0, 1).toUpperCase()}
                </div>
              )}
              <span className="max-w-[180px] truncate">{user?.name || user?.email}</span>
            </div>
            <button onClick={handleLogout} className="rounded-lg border border-white/10 bg-white/5 p-2 text-slate-300 hover:border-red-400/30 hover:text-red-300" title="Sign out">
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid w-full max-w-[1600px] flex-1 grid-cols-1 gap-4 p-4 lg:grid-cols-[320px_minmax(0,1fr)]">
        <aside className="flex min-h-[300px] flex-col gap-4">
          <div className="glass rounded-2xl p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-display text-sm font-semibold text-white">Documents</h2>
              <button onClick={open} className="inline-flex items-center gap-1 rounded-lg bg-cyan/15 px-2.5 py-1.5 text-xs font-medium text-cyan hover:bg-cyan/25">
                <Plus size={14} /> Upload
              </button>
            </div>

            <div
              onClick={open}
              className={`mb-3 flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-4 py-6 text-center transition ${
                isDragActive ? 'border-cyan bg-cyan/10 shadow-glow' : 'border-white/15 bg-white/[0.02] hover:border-cyan/40'
              }`}
            >
              <div className={`mb-2 rounded-full p-3 ${isDragActive ? 'bg-cyan/20 text-cyan' : 'bg-white/5 text-slate-300'}`}>
                {uploading ? <Loader2 size={20} className="animate-spin" /> : <FileUp size={20} />}
              </div>
              <p className="text-sm text-slate-200">{isDragActive ? 'Drop to upload' : 'Drop files here'}</p>
              <p className="mt-1 text-[11px] text-slate-500">PDF, DOCX, PPTX, XLSX, images, video</p>
              {Object.keys(uploadProgress).length > 0 && (
                <div className="mt-3 w-full space-y-2 text-left">
                  {Object.entries(uploadProgress).map(([key, item]) => (
                    <div key={key}>
                      <div className="mb-1 flex items-center justify-between gap-2 text-[11px]">
                        <span className="truncate text-slate-300">{item.name}</span>
                        <span className="shrink-0 text-cyan">{item.percent}%</span>
                      </div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-white/10">
                        <div className="h-full rounded-full bg-gradient-to-r from-cyan to-violet transition-all" style={{ width: `${item.percent}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="scrollbar-thin max-h-[280px] space-y-2 overflow-auto pr-1">
              {documents.length === 0 && <p className="py-4 text-center text-xs text-slate-500">No documents yet.</p>}
              {documents.map((doc) => (
                <div key={doc.id} className={`group rounded-xl border p-3 transition ${selectedDocIds.includes(doc.id) ? 'border-cyan/40 bg-cyan/5' : 'border-white/10 bg-white/[0.02] hover:border-white/20'}`}>
                  <div className="flex items-start gap-2">
                    <button onClick={() => toggleDocSelection(doc.id)} className={`mt-0.5 flex h-5 w-5 items-center justify-center rounded border ${selectedDocIds.includes(doc.id) ? 'border-cyan bg-cyan/20 text-cyan' : 'border-white/20 text-transparent'}`}>✓</button>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 text-slate-200">
                        <span className="text-slate-400">{fileIcon(doc.mime_type)}</span>
                        <span className="truncate text-sm">{doc.filename}</span>
                      </div>
                      <div className="mt-2 flex items-center gap-2">
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-wide ${statusColor(doc.status)}`}>{doc.status}</span>
                        <span className="text-[10px] text-slate-500">{(doc.size_bytes / 1024 / 1024).toFixed(2)} MB</span>
                      </div>
                      {doc.error && <p className="mt-1 truncate text-[10px] text-red-400" title={doc.error}>{doc.error}</p>}
                    </div>
                    <div className="flex flex-col gap-1">
                      <button onClick={() => handleDeleteDoc(doc.id)} className="rounded p-1 text-slate-500 opacity-0 hover:bg-red-500/10 hover:text-red-400 group-hover:opacity-100" title="Delete">
                        <Trash2 size={14} />
                      </button>
                      {doc.status !== 'ready' && (
                        <button onClick={() => handleRetryDoc(doc.id)} className="rounded p-1 text-slate-500 opacity-0 hover:bg-cyan/10 hover:text-cyan group-hover:opacity-100" title="Retry ingest">
                          <RotateCcw size={14} />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            <button
              onClick={startChat}
              className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan to-violet px-4 py-2.5 text-sm font-semibold text-slate-950 hover:opacity-95"
            >
              <Sparkles size={16} /> New chat from selected
            </button>
            {statusMsg && <p className="mt-2 text-xs text-slate-400">{statusMsg}</p>}
          </div>

          <div className="glass rounded-2xl p-4">
            <h2 className="mb-3 font-display text-sm font-semibold text-white">Chats</h2>
            <div className="scrollbar-thin max-h-[240px] space-y-2 overflow-auto pr-1">
              {chats.length === 0 && <p className="py-3 text-center text-xs text-slate-500">No chats yet.</p>}
              {chats.map((c) => (
                <div key={c.id} className={`group flex items-center gap-2 rounded-xl border px-3 py-2 ${activeChatId === c.id ? 'border-violet/40 bg-violet/10' : 'border-white/10 bg-white/[0.02] hover:border-white/20'}`}>
                  <button onClick={() => setActiveChatId(c.id)} className="flex min-w-0 flex-1 items-center gap-2 text-left">
                    <MessageSquare size={14} className="shrink-0 text-slate-400" />
                    <span className="truncate text-sm text-slate-200">{c.title}</span>
                  </button>
                  <button onClick={() => handleDeleteChat(c.id)} className="rounded p-1 text-slate-500 opacity-0 hover:text-red-400 group-hover:opacity-100">
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </aside>

        <main className="glass-strong flex min-h-[70vh] flex-col rounded-2xl">
          <div className="border-b border-white/10 px-5 py-4">
            <div className="flex items-center justify-between gap-4">
              <div>
                <h2 className="font-display text-lg font-semibold text-white">{activeChat?.title || 'Document chat'}</h2>
                <p className="text-xs text-slate-400">
                  {activeChat ? `Ask questions grounded in ${activeChat.document_ids.length} document(s).` : 'Create a chat from selected ready documents.'}
                </p>
              </div>
              <div className="hidden rounded-full border border-cyan/20 bg-cyan/5 px-3 py-1 text-[11px] text-cyan sm:block">
                RAG-powered answers with citations
              </div>
            </div>
          </div>

          <div className="scrollbar-thin flex-1 space-y-4 overflow-auto p-5">
            {!activeChat && messages.length === 0 && !streamingText && (
              <div className="mx-auto flex max-w-lg flex-col items-center justify-center py-16 text-center">
                <div className="pulse-ring mb-5 rounded-full border border-cyan/30 bg-cyan/10 p-5 text-cyan shadow-glow">
                  <Sparkles size={28} />
                </div>
                <h3 className="font-display text-2xl font-bold text-white">Ready when you are</h3>
                <p className="mt-2 text-sm text-slate-400">Upload a document, wait for it to become ready, select it, and start a chat. Answers will include source citations.</p>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`flex gap-3 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                {m.role === 'assistant' && (
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-cyan/15 text-cyan"><Bot size={16} /></div>
                )}
                <div className={`max-w-[85%] rounded-2xl px-4 py-3 ${m.role === 'user' ? 'bg-gradient-to-r from-violet/30 to-cyan/20 border border-white/10 text-white' : 'glass border border-white/10 text-slate-100'}`}>
                  {m.role === 'assistant' ? (
                    <div className="prose-doc text-sm leading-relaxed"><ReactMarkdown>{m.content}</ReactMarkdown></div>
                  ) : (
                    <p className="whitespace-pre-wrap text-sm leading-relaxed">{m.content}</p>
                  )}
                  {m.citations_json && m.citations_json.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {m.citations_json.map((c) => (
                        <span key={`${m.id}-${c.id}`} className="rounded-full border border-cyan/25 bg-cyan/10 px-2 py-0.5 text-[10px] font-medium text-cyan" title={c.snippet || ''}>
                          [{c.id}] {citationLabel(c)}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                {m.role === 'user' && (
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/10 text-slate-200"><UserIcon size={16} /></div>
                )}
              </div>
            ))}

            <AnimatePresence>
              {sending && (
                <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex gap-3">
                  <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-cyan/15 text-cyan"><Bot size={16} /></div>
                  <div className="max-w-[85%] rounded-2xl border border-white/10 glass px-4 py-3">
                    {streamingText ? (
                      <div className="prose-doc text-sm leading-relaxed text-slate-100"><ReactMarkdown>{streamingText}</ReactMarkdown></div>
                    ) : (
                      <div className="flex items-center gap-2 text-sm text-slate-400">
                        <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-cyan" />
                        Thinking across your document...
                      </div>
                    )}
                    {streamingCitations.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {streamingCitations.map((c) => (
                          <span key={`live-${c.id}`} className="rounded-full border border-cyan/25 bg-cyan/10 px-2 py-0.5 text-[10px] font-medium text-cyan">
                            [{c.id}] {citationLabel(c)}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
            <div ref={bottomRef} />
          </div>

          <div className="border-t border-white/10 p-4">
            <div className="flex items-end gap-3">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend() }
                }}
                placeholder={activeChat ? 'Ask a question about your document...' : 'Create a chat first (select ready docs on the left)'}
                rows={1}
                className="max-h-40 min-h-[48px] flex-1 resize-y rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white outline-none placeholder:text-slate-500 focus:border-cyan/40"
              />
              <button
                onClick={handleSend}
                disabled={sending || !activeChatId || !input.trim()}
                className="flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-r from-cyan to-violet text-slate-950 transition hover:opacity-95 disabled:opacity-40"
              >
                {sending ? <Loader2 size={18} className="animate-spin" /> : <Send size={18} />}
              </button>
            </div>
            <p className="mt-2 text-[11px] text-slate-500">Answers are grounded in your uploaded documents. Always verify important information.</p>
          </div>
        </main>
      </div>
    </div>
  )
}
