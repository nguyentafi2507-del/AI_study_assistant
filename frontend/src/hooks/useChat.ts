import { useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import api from "@/lib/api";
import { useChatStore } from "@/store/chatStore";
import { DOCS_KEY, DocumentItem } from "@/hooks/useDocuments";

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
    setTyping,
    getActiveConversation,
  } = useChatStore();

  const activeConversation = getActiveConversation();
  const activeSession = activeConversation?.sessions.find(
    (s) => s.id === activeConversation.activeSessionId
  );

  const sendMessageMutation = useMutation({
    mutationFn: async ({
      conversationId,
      sessionId,
      displayContent,
      message,
      mentionedIds,
    }: {
      conversationId: string;
      sessionId: string;
      displayContent: string; // hiện trong khung chat (kèm @thẻ)
      message: string; // gửi cho backend
      mentionedIds: string[];
    }) => {
      addMessage(conversationId, sessionId, { role: "user", content: displayContent });
      setTyping(true);

      // conversation_id = cuộc trò chuyện ngoài → AI tìm trên TẤT CẢ tài liệu chung
      const res = await api.post(
        "/study/chat",
        {
          message,
          conversation_id: conversationId,
          mentioned_document_ids: mentionedIds,
        },
        { timeout: 180000 } // LLM local có thể trả lời lâu
      );
      return res.data.response as string;
    },
    onSuccess: (response, { conversationId, sessionId }) => {
      addMessage(conversationId, sessionId, { role: "assistant", content: response });
      setTyping(false);
    },
    onError: (error: any) => {
      setTyping(false);
      const detail = error?.response?.data?.detail;
      toast.error(
        !error?.response
          ? "Không kết nối được tới máy chủ"
          : typeof detail === "string"
          ? detail
          : "Gửi tin nhắn thất bại, thử lại sau."
      );
    },
  });

  // Gửi tin nhắn vào phiên đang mở, kèm các tài liệu được gắn thẻ (nếu có)
  const sendMessage = (content: string, mentions: { id: string; title: string }[] = []) => {
    const text = content.trim();
    if (!text) return;

    let conv = getActiveConversation();
    if (!conv) conv = createConversation();

    const docs = queryClient.getQueryData<DocumentItem[]>(DOCS_KEY) ?? [];
    const ready = docs.filter((d) => d.conversation_id === conv!.id && d.status === "READY");
    if (ready.length === 0) {
      toast.error("Cuộc trò chuyện này chưa có tài liệu sẵn sàng. Hãy upload PDF ở khung bên phải.");
      return;
    }

    const session = conv.sessions.find((s) => s.id === conv!.activeSessionId) ?? createSession(conv.id);

    const tagLine = mentions.map((m) => `@${m.title}`).join(" ");
    sendMessageMutation.mutate({
      conversationId: conv.id,
      sessionId: session.id,
      displayContent: tagLine ? `${tagLine}\n${text}` : text,
      message: text,
      mentionedIds: mentions.map((m) => m.id),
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
    queryClient.invalidateQueries({ queryKey: DOCS_KEY });
    return true;
  };

  return {
    conversations,
    activeConversationId,
    activeConversation,
    activeSession,
    isTyping,
    isSending: sendMessageMutation.isPending,
    setActiveConversation,
    createConversation,
    updateConversationTitle,
    deleteConversation,
    createSession,
    setActiveSession,
    deleteSession,
    sendMessage,
  };
}