import { create } from "zustand";
import { persist } from "zustand/middleware";

// Nguồn tham khảo đi kèm câu trả lời của AI (từ backend /study/chat/stream)
export interface ChatSource {
  document_id: string;
  title: string;
  page: number | null; // null với tài liệu upload trước khi có tính năng trích dẫn trang
  snippet: string;
  score: number;
}

export interface AgentToolStep {
  tool: string;
  label: string;
  status: "running" | "done";
}

export interface AgentArtifact {
  type: "quiz" | "flashcards" | "learning_path" | string;
  id: string;
  title: string;
  subtitle?: string;
  url: string;
}

export interface AgentPendingAction {
  tool: string;
  label: string;
  args: Record<string, any>;
}

export interface AgentEvalSummary {
  overall_score: number;
  groundedness: number;
  clarity: number;
  completeness: number;
  feedback?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  sources?: ChatSource[];
  toolSteps?: AgentToolStep[];
  artifacts?: AgentArtifact[];
  planSteps?: string[];
  pendingActions?: AgentPendingAction[];
  pendingPrompt?: string;
  evaluation?: AgentEvalSummary;
  groundingNote?: string;
  thinking?: string;
  thinkingDurationMs?: number;
}

// Một phiên trò chuyện: lịch sử tin nhắn riêng
export interface ChatSession {
  id: string;
  title: string;
  messages: ChatMessage[];
  createdAt: string;
}

// Một cuộc trò chuyện: chứa tài liệu dùng chung (conversation_id ở backend) và nhiều phiên
export interface Conversation {
  id: string;
  title: string;
  sessions: ChatSession[];
  activeSessionId: string | null;
  createdAt: string;
}

const DEFAULT_TITLE = "Cuộc trò chuyện mới";
const DEFAULT_SESSION_TITLE = "Phiên mới";

function uid(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function newSession(): ChatSession {
  return { id: uid(), title: DEFAULT_SESSION_TITLE, messages: [], createdAt: new Date().toISOString() };
}

/** Tin nhắn mới nhất trong mọi phiên của cuộc trò chuyện */
export function getLastMessage(conv: Conversation): ChatMessage | undefined {
  let last: ChatMessage | undefined;
  for (const s of conv.sessions) {
    const m = s.messages[s.messages.length - 1];
    if (m && (!last || m.createdAt > last.createdAt)) last = m;
  }
  return last;
}

export function getLastActivity(conv: Conversation): string {
  return getLastMessage(conv)?.createdAt ?? conv.createdAt;
}

interface ChatState {
  conversations: Conversation[];
  activeConversationId: string | null;
  isTyping: boolean;

  setActiveConversation: (id: string | null) => void;
  createConversation: () => Conversation;
  ensureConversation: (id: string, title?: string) => Conversation;
  updateConversationTitle: (id: string, title: string) => void;
  deleteConversation: (id: string) => void;

  createSession: (conversationId: string) => ChatSession;
  setActiveSession: (conversationId: string, sessionId: string) => void;
  renameSession: (conversationId: string, sessionId: string, title: string) => void;
  deleteSession: (conversationId: string, sessionId: string) => void;
  addMessage: (
    conversationId: string,
    sessionId: string,
    msg: {
      role: "user" | "assistant";
      content: string;
      sources?: ChatSource[];
      toolSteps?: AgentToolStep[];
      artifacts?: AgentArtifact[];
      planSteps?: string[];
      pendingActions?: AgentPendingAction[];
      pendingPrompt?: string;
      evaluation?: AgentEvalSummary;
      groundingNote?: string;
      thinking?: string;
      thinkingDurationMs?: number;
    }
  ) => void;

  setTyping: (typing: boolean) => void;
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
        const session = newSession();
        const conv: Conversation = {
          id: uid(),
          title: DEFAULT_TITLE,
          sessions: [session],
          activeSessionId: session.id,
          createdAt: new Date().toISOString(),
        };
        set((s) => ({
          conversations: [conv, ...s.conversations],
          activeConversationId: conv.id,
        }));
        return conv;
      },

      ensureConversation: (id, title) => {
        const existing = get().conversations.find((c) => c.id === id);
        if (existing) {
          set({ activeConversationId: existing.id });
          return existing;
        }
        const session = newSession();
        const conv: Conversation = {
          id,
          title: title?.trim() || DEFAULT_TITLE,
          sessions: [session],
          activeSessionId: session.id,
          createdAt: new Date().toISOString(),
        };
        set((s) => ({
          conversations: [conv, ...s.conversations],
          activeConversationId: conv.id,
        }));
        return conv;
      },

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

      createSession: (conversationId) => {
        const session = newSession();
        set((s) => ({
          conversations: s.conversations.map((c) =>
            c.id === conversationId
              ? { ...c, sessions: [session, ...c.sessions], activeSessionId: session.id }
              : c
          ),
        }));
        return session;
      },

      setActiveSession: (conversationId, sessionId) =>
        set((s) => ({
          conversations: s.conversations.map((c) =>
            c.id === conversationId ? { ...c, activeSessionId: sessionId } : c
          ),
        })),

      renameSession: (conversationId, sessionId, title) =>
        set((s) => ({
          conversations: s.conversations.map((c) =>
            c.id === conversationId
              ? {
                  ...c,
                  sessions: c.sessions.map((sess) =>
                    sess.id === sessionId ? { ...sess, title: title.trim() || sess.title } : sess
                  ),
                }
              : c
          ),
        })),

      deleteSession: (conversationId, sessionId) =>
        set((s) => ({
          conversations: s.conversations.map((c) => {
            if (c.id !== conversationId) return c;
            let sessions = c.sessions.filter((x) => x.id !== sessionId);
            if (sessions.length === 0) sessions = [newSession()]; // luôn còn ít nhất 1 phiên
            const activeSessionId =
              c.activeSessionId === sessionId || !sessions.some((x) => x.id === c.activeSessionId)
                ? sessions[0].id
                : c.activeSessionId;
            return { ...c, sessions, activeSessionId };
          }),
        })),

      addMessage: (conversationId, sessionId, msg) =>
        set((s) => ({
          conversations: s.conversations.map((c) => {
            if (c.id !== conversationId) return c;
            const message: ChatMessage = {
              id: uid(),
              role: msg.role,
              content: msg.content,
              createdAt: new Date().toISOString(),
              ...(msg.sources && msg.sources.length > 0 ? { sources: msg.sources } : {}),
              ...(msg.toolSteps && msg.toolSteps.length > 0 ? { toolSteps: msg.toolSteps } : {}),
              ...(msg.artifacts && msg.artifacts.length > 0 ? { artifacts: msg.artifacts } : {}),
              ...(msg.planSteps && msg.planSteps.length > 0 ? { planSteps: msg.planSteps } : {}),
              ...(msg.pendingActions && msg.pendingActions.length > 0 ? { pendingActions: msg.pendingActions } : {}),
              ...(msg.pendingPrompt ? { pendingPrompt: msg.pendingPrompt } : {}),
              ...(msg.groundingNote ? { groundingNote: msg.groundingNote } : {}),
              ...(msg.thinking && msg.thinking.trim() ? { thinking: msg.thinking.trim() } : {}),
              ...(typeof msg.thinkingDurationMs === "number" ? { thinkingDurationMs: msg.thinkingDurationMs } : {}),
            };
            const isFirstUserMsg = msg.role === "user";
            return {
              ...c,
              // Tên cuộc trò chuyện tự đặt theo câu hỏi đầu tiên (đổi lại được bằng nút bút chì)
              title: c.title === DEFAULT_TITLE && isFirstUserMsg ? msg.content.slice(0, 40) : c.title,
              sessions: c.sessions.map((x) =>
                x.id !== sessionId
                  ? x
                  : {
                      ...x,
                      title:
                        x.title === DEFAULT_SESSION_TITLE && isFirstUserMsg
                          ? msg.content.slice(0, 40)
                          : x.title,
                      messages: [...x.messages, message],
                    }
              ),
            };
          }),
        })),

      setTyping: (typing) => set({ isTyping: typing }),

      getActiveConversation: () => {
        const { conversations, activeConversationId } = get();
        return conversations.find((c) => c.id === activeConversationId);
      },
    }),
    {
      name: "asa-chat",
      version: 1,
      // Dữ liệu cũ: cuộc trò chuyện có `messages` trực tiếp → gói thành 1 phiên
      migrate: (persisted: any) => {
        const conversations = (persisted?.conversations ?? []).map((c: any) => {
          if (Array.isArray(c.sessions)) return c;
          const { messages, ...rest } = c;
          const session: ChatSession = {
            id: uid(),
            title: messages?.[0]?.content?.slice(0, 40) || DEFAULT_SESSION_TITLE,
            messages: messages ?? [],
            createdAt: c.createdAt ?? new Date().toISOString(),
          };
          return { ...rest, sessions: [session], activeSessionId: session.id };
        });
        return { ...persisted, conversations };
      },
      partialize: (s) => ({
        conversations: s.conversations,
        activeConversationId: s.activeConversationId,
      }),
    }
  )
);