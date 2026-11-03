import { create } from "zustand";
import { persist } from "zustand/middleware";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
}

export interface Conversation {
  id: string;
  title: string;
  messages: ChatMessage[];
  createdAt: string;
}

const DEFAULT_TITLE = "Cuộc trò chuyện mới";

function uid(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

interface ChatState {
  conversations: Conversation[];
  activeConversationId: string | null;
  isTyping: boolean;

  setActiveConversation: (id: string | null) => void;
  createConversation: () => Conversation;
  addMessage: (conversationId: string, msg: { role: "user" | "assistant"; content: string }) => void;
  setTyping: (typing: boolean) => void;
  updateConversationTitle: (id: string, title: string) => void;
  deleteConversation: (id: string) => void;
  getActiveConversation: () => Conversation | undefined;
}

export const useChatStore = create<ChatState>()(
  persist(
    (set, get) => ({
      conversations: [],
      activeConversationId: null,
      isTyping: false,

      setActiveConversation: (id) => set({ activeConversationId: id }),

      createConversation: () => {
        const conv: Conversation = {
          id: uid(),
          title: DEFAULT_TITLE,
          messages: [],
          createdAt: new Date().toISOString(),
        };
        set((s) => ({
          conversations: [conv, ...s.conversations],
          activeConversationId: conv.id,
        }));
        return conv;
      },

      addMessage: (conversationId, msg) =>
        set((s) => ({
          conversations: s.conversations.map((c) => {
            if (c.id !== conversationId) return c;
            const message: ChatMessage = {
              id: uid(),
              role: msg.role,
              content: msg.content,
              createdAt: new Date().toISOString(),
            };
            const title =
              c.title === DEFAULT_TITLE && msg.role === "user" ? msg.content.slice(0, 40) : c.title;
            return { ...c, title, messages: [...c.messages, message] };
          }),
        })),

      setTyping: (typing) => set({ isTyping: typing }),

      updateConversationTitle: (id, title) =>
        set((s) => ({
          conversations: s.conversations.map((c) => (c.id === id ? { ...c, title } : c)),
        })),

      deleteConversation: (id) =>
        set((s) => {
          const conversations = s.conversations.filter((c) => c.id !== id);
          return {
            conversations,
            activeConversationId:
              s.activeConversationId === id ? conversations[0]?.id ?? null : s.activeConversationId,
          };
        }),

      getActiveConversation: () => {
        const { conversations, activeConversationId } = get();
        return conversations.find((c) => c.id === activeConversationId);
      },
    }),
    {
      name: "asa-chat",
      partialize: (s) => ({
        conversations: s.conversations,
        activeConversationId: s.activeConversationId,
      }),
    }
  )
);