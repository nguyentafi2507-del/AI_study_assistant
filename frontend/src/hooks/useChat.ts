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
    addMessage,
    setTyping,
    updateConversationTitle,
    deleteConversation: removeConversation,
    getActiveConversation,
  } = useChatStore();

  const sendMessageMutation = useMutation({
    mutationFn: async ({
      conversationId,
      displayContent,
      message,
      mentionedIds,
    }: {
      conversationId: string;
      displayContent: string; // hiện trong khung chat (kèm @thẻ)
      message: string; // gửi cho backend
      mentionedIds: string[];
    }) => {
      addMessage(conversationId, { role: "user", content: displayContent });
      setTyping(true);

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
    onSuccess: (response, { conversationId }) => {
      addMessage(conversationId, { role: "assistant", content: response });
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

  // Gửi tin nhắn cho phiên đang mở, kèm các tài liệu được gắn thẻ (nếu có)
  const sendMessage = (content: string, mentions: { id: string; title: string }[] = []) => {
    const text = content.trim();
    if (!text) return;

    let conv = getActiveConversation();
    if (!conv) conv = createConversation();

    const docs = queryClient.getQueryData<DocumentItem[]>(DOCS_KEY) ?? [];
    const ready = docs.filter((d) => d.conversation_id === conv!.id && d.status === "READY");
    if (ready.length === 0) {
      toast.error("Phiên này chưa có tài liệu sẵn sàng. Hãy upload PDF ở khung bên phải.");
      return;
    }

    const tagLine = mentions.map((m) => `@${m.title}`).join(" ");
    sendMessageMutation.mutate({
      conversationId: conv.id,
      displayContent: tagLine ? `${tagLine}\n${text}` : text,
      message: text,
      mentionedIds: mentions.map((m) => m.id),
    });
  };

  // Xóa phiên: xóa tài liệu của phiên trên server trước, rồi mới xóa phiên
  const deleteConversation = async (id: string): Promise<boolean> => {
    try {
      await api.delete(`/documents/conversation/${id}`);
    } catch (error: any) {
      toast.error(
        !error?.response ? "Không kết nối được tới máy chủ" : "Xóa tài liệu của đoạn chat thất bại"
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
    isTyping,
    activeConversation: getActiveConversation(),
    setActiveConversation,
    createConversation,
    sendMessage,
    isSending: sendMessageMutation.isPending,
    updateConversationTitle,
    deleteConversation,
  };
}