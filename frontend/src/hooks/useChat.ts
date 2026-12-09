import { useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import toast from "react-hot-toast";
import api from "@/lib/api";
import { authStorage } from "@/lib/auth";
import { useChatStore, type AgentArtifact, type ChatSource } from "@/store/chatStore";
import { useStreamStore } from "@/store/streamStore";
import { DOCS_KEY } from "@/hooks/useDocuments";
import { flashcardSetsKey, learningPathsKey, quizzesKey } from "@/hooks/useStudy";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

// Hiệu ứng gõ chữ: mỗi nhịp đưa một phần chữ đang chờ ra màn hình
const TICK_MS = 30;
const CATCH_UP_DIVISOR = 6; // chữ chờ càng nhiều thì mỗi nhịp hiện càng nhiều (đuổi kịp, không bị trễ)

class StreamHttpError extends Error {}

let activeController: AbortController | null = null;

/** Dừng câu trả lời đang được tạo (phần chữ đã hiện vẫn được giữ lại). */
export function stopGeneration() {
  activeController?.abort();
}

async function readError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
  } catch {
    // body không phải JSON
  }
  return "Gửi tin nhắn thất bại, thử lại sau.";
}

/** Mở kết nối stream; hết hạn token (401) thì làm mới rồi thử lại một lần, giống interceptor của axios. */
async function openStream(body: unknown, signal: AbortSignal): Promise<Response> {
  const doFetch = () =>
    fetch(`${API_URL}/study/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${authStorage.getAccessToken() ?? ""}`,
      },
      body: JSON.stringify(body),
      signal,
    });

  let res = await doFetch();
  if (res.status === 401) {
    const refreshToken = authStorage.getRefreshToken();
    if (!refreshToken) {
      authStorage.clearTokens();
      window.location.href = "/login";
      throw new StreamHttpError("Phiên đăng nhập đã hết hạn.");
    }
    try {
      const { data } = await axios.post(`${API_URL}/auth/refresh`, { refresh_token: refreshToken });
      authStorage.setTokens(data.access_token, data.refresh_token);
    } catch {
      authStorage.clearTokens();
      window.location.href = "/login";
      throw new StreamHttpError("Phiên đăng nhập đã hết hạn.");
    }
    res = await doFetch();
  }
  return res;
}

function parseEvent(block: string): any | null {
  const data = block
    .split("\n")
    .filter((l) => l.startsWith("data:"))
    .map((l) => l.slice(5).trimStart())
    .join("\n");
  if (!data) return null;
  try {
    return JSON.parse(data);
  } catch {
    return null;
  }
}

async function streamAnswer(p: {
  conversationId: string;
  sessionId: string;
  message: string;
  mentionedIds: string[];
  history: { role: string; content: string }[];
  requireApproval?: boolean;
  tutorMode?: string;
  documentScope?: "selected" | "workspace" | "all_allowed";
  allowExternal?: boolean;
  workspaceId?: string;
  llmProvider?: string;
  llmModel?: string;
  onArtifacts?: (artifacts: AgentArtifact[]) => void;
}) {
  const chat = useChatStore.getState();
  const controller = new AbortController();
  activeController = controller;

  let pending = ""; // chữ đã nhận từ server nhưng chưa hiện ra màn hình
  controller.signal.addEventListener("abort", () => {
    pending = ""; // dừng: bỏ phần chưa hiện, giữ phần đã hiện
  });

  chat.setTyping(true);
  useStreamStore.getState().start(p.conversationId, p.sessionId);

  const tick = setInterval(() => {
    if (!pending) return;
    const n = Math.max(1, Math.ceil(pending.length / CATCH_UP_DIVISOR));
    useStreamStore.getState().append(pending.slice(0, n));
    pending = pending.slice(n);
  }, TICK_MS);

  try {
    const res = await openStream(
      {
        message: p.message,
        conversation_id: p.conversationId,
        session_id: p.sessionId,
        workspace_id: p.workspaceId || undefined,
        document_scope: p.documentScope || "workspace",
        allow_external: !!p.allowExternal,
        mentioned_document_ids: p.mentionedIds,
        history: p.history,
        use_agent: true,
        require_approval: !!p.requireApproval,
        tutor_mode: p.tutorMode || "default",
        llm_provider: p.llmProvider || undefined,
        llm_model: p.llmModel || undefined,
      },
      controller.signal
    );
    if (!res.ok) throw new StreamHttpError(await readError(res));
    if (!res.body) throw new StreamHttpError("Máy chủ không hỗ trợ trả lời dạng stream.");

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    let finished = false;

    while (!finished) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });

      let idx: number;
      while ((idx = buf.indexOf("\n\n")) !== -1) {
        const evt = parseEvent(buf.slice(0, idx));
        buf = buf.slice(idx + 2);
        if (!evt) continue;

        if (evt.type === "tool_start") {
          useStreamStore.getState().startTool(evt.tool ?? "", evt.label ?? evt.tool ?? "Đang xử lý...");
        } else if (evt.type === "tool_end") {
          useStreamStore.getState().finishTool(evt.tool ?? "");
        } else if (evt.type === "plan") {
          useStreamStore.getState().setPlan(evt.steps ?? []);
        } else if (evt.type === "approval_required") {
          useStreamStore.getState().setPendingActions(evt.actions ?? []);
        } else if (evt.type === "evaluation") {
          if (evt.evaluation) useStreamStore.getState().setEvaluation(evt.evaluation);
        } else if (evt.type === "grounding_note") {
          if (evt.message) useStreamStore.getState().setGroundingNote(String(evt.message));
        } else if (evt.type === "sources") {
          useStreamStore.getState().setSources((evt.sources ?? []) as ChatSource[]);
        } else if (evt.type === "artifacts") {
          const arts = (evt.artifacts ?? []) as AgentArtifact[];
          useStreamStore.getState().setArtifacts(arts);
          p.onArtifacts?.(arts);
        } else if (evt.type === "token") {
          pending += evt.text ?? "";
        } else if (evt.type === "error") {
          throw new StreamHttpError(evt.detail || "Lỗi khi gọi AI.");
        } else if (evt.type === "done") {
          finished = true;
          break;
        }
      }
    }

    // Đợi hiệu ứng gõ chữ hiện nốt phần còn lại
    await new Promise<void>((resolve) => {
      const wait = setInterval(() => {
        if (!pending) {
          clearInterval(wait);
          resolve();
        }
      }, TICK_MS);
    });
  } catch (error: any) {
    if (error?.name !== "AbortError") {
      const errMsg =
        error instanceof StreamHttpError
          ? error.message
          : error instanceof TypeError
            ? "Không kết nối được tới máy chủ"
            : "Gửi tin nhắn thất bại, thử lại sau.";
      toast.error(errMsg);
      const cur = useStreamStore.getState().active;
      if (cur && !cur.content.trim()) {
        useStreamStore.getState().append(`⚠️ **Không thể tạo câu trả lời:** ${errMsg}`);
      }
    }
  } finally {
    clearInterval(tick);
    // Lưu phần đã hiện (cả khi người dùng dừng giữa chừng hoặc lỗi giữa chừng)
    const final = useStreamStore.getState().active;
    if (final && (final.content.trim() || final.artifacts.length > 0 || final.pendingActions.length > 0)) {
      chat.addMessage(p.conversationId, p.sessionId, {
        role: "assistant",
        content: final.content,
        sources: final.sources,
        toolSteps: final.toolSteps.map((t) => ({ ...t, status: "done" })),
        artifacts: final.artifacts,
        planSteps: final.planSteps,
        pendingActions: final.pendingActions,
        pendingPrompt: final.pendingActions.length > 0 ? p.message : undefined,
        evaluation: final.evaluation ?? undefined,
        groundingNote: final.groundingNote ?? undefined,
      });
    } else if (final && !controller.signal.aborted) {
      chat.addMessage(p.conversationId, p.sessionId, {
        role: "assistant",
        content: "⚠️ Không nhận được phản hồi từ mô hình AI. Bạn hãy thử gửi lại hoặc đổi mô hình khác nhé.",
      });
    }
    useStreamStore.getState().end();
    chat.setTyping(false);
    if (activeController === controller) activeController = null;
  }
}

export function useChat() {
  const queryClient = useQueryClient();
  const {
    conversations,
    activeConversationId,
    isTyping,
    setActiveConversation,
    createConversation,
    updateConversationTitle,
    deleteConversation: removeConversation,
    createSession,
    setActiveSession,
    deleteSession,
    addMessage,
    getActiveConversation,
  } = useChatStore();

  const activeConversation = getActiveConversation();
  const activeSession = activeConversation?.sessions.find(
    (s) => s.id === activeConversation.activeSessionId
  );

  // Gửi tin nhắn vào phiên đang mở, kèm các tài liệu được gắn thẻ (nếu có) và tùy chọn Human-in-the-loop / Document Scope
  const sendMessage = (
    content: string,
    mentions: { id: string; title: string }[] = [],
    options?: {
      requireApproval?: boolean;
      tutorMode?: string;
      documentScope?: "selected" | "workspace" | "all_allowed";
      allowExternal?: boolean;
      workspaceId?: string;
      llmProvider?: string;
      llmModel?: string;
    }
  ) => {
    const text = content.trim();
    if (!text) return;
    if (useChatStore.getState().isTyping) return; // đang trả lời, chờ xong hoặc bấm Dừng

    let conv = getActiveConversation();
    if (!conv) conv = createConversation();

    const session = conv.sessions.find((s) => s.id === conv!.activeSessionId) ?? createSession(conv.id);

    // Lấy 10 tin nhắn gần nhất làm ngữ cảnh hội thoại cho LangGraph Agent
    const history = session.messages.slice(-10).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    const tagLine = mentions.map((m) => `@${m.title}`).join(" ");
    // displayContent hiện trong khung chat (kèm @thẻ); message gửi cho backend
    addMessage(conv.id, session.id, { role: "user", content: tagLine ? `${tagLine}\n${text}` : text });

    const convId = conv.id;
    void streamAnswer({
      conversationId: convId,
      sessionId: session.id,
      message: text,
      mentionedIds: mentions.map((m) => m.id),
      history,
      requireApproval: options?.requireApproval,
      tutorMode: options?.tutorMode,
      documentScope: options?.documentScope,
      allowExternal: options?.allowExternal,
      workspaceId: options?.workspaceId,
      llmProvider: options?.llmProvider,
      llmModel: options?.llmModel,
      onArtifacts: (arts) => {
        for (const a of arts) {
          if (a.type === "quiz") queryClient.invalidateQueries({ queryKey: quizzesKey(convId) });
          else if (a.type === "flashcards") queryClient.invalidateQueries({ queryKey: flashcardSetsKey(convId) });
          else if (a.type === "learning_path") queryClient.invalidateQueries({ queryKey: learningPathsKey(convId) });
        }
      },
    });
  };

  // Xóa cuộc trò chuyện: xóa tài liệu/quiz/flashcard/roadmap trên server trước, rồi mới xóa ở client
  const deleteConversation = async (id: string): Promise<boolean> => {
    try {
      await api.delete(`/documents/conversation/${id}`);
    } catch (error: any) {
      toast.error(
        !error?.response ? "Không kết nối được tới máy chủ" : "Xóa dữ liệu của cuộc trò chuyện thất bại"
      );
      return false;
    }
    removeConversation(id);
    await queryClient.invalidateQueries({ refetchType: "all" });
    return true;
  };

  return {
    conversations,
    activeConversationId,
    activeConversation,
    activeSession,
    isTyping,
    isSending: isTyping,
    setActiveConversation,
    createConversation,
    updateConversationTitle,
    deleteConversation,
    createSession,
    setActiveSession,
    deleteSession,
    sendMessage,
    stopGeneration,
  };
}