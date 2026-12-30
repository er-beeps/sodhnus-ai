import { create } from 'zustand'
import type { ChatItem, DocumentItem, User } from '../lib/api'

type State = {
  user: User | null
  documents: DocumentItem[]
  chats: ChatItem[]
  activeChatId: string | null
  selectedDocIds: string[]
  setUser: (user: User | null) => void
  setDocuments: (docs: DocumentItem[]) => void
  setChats: (chats: ChatItem[]) => void
  setActiveChatId: (id: string | null) => void
  toggleDocSelection: (id: string) => void
  setSelectedDocIds: (ids: string[]) => void
}

export const useAppStore = create<State>((set) => ({
  user: null,
  documents: [],
  chats: [],
  activeChatId: null,
  selectedDocIds: [],
  setUser: (user) => set({ user }),
  setDocuments: (documents) => set({ documents }),
  setChats: (chats) => set({ chats }),
  setActiveChatId: (activeChatId) => set({ activeChatId }),
  toggleDocSelection: (id) =>
    set((s) => ({
      selectedDocIds: s.selectedDocIds.includes(id)
        ? s.selectedDocIds.filter((x) => x !== id)
        : [...s.selectedDocIds, id],
    })),
  setSelectedDocIds: (selectedDocIds) => set({ selectedDocIds }),
}))
