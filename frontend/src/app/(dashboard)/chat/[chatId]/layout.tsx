"use client";

import { use, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useChatStore } from "@/store/chatStore";
import { Sidebar } from "@/components/layout/Sidebar";
import { WorkspaceTopbar } from "@/components/layout/WorkspaceTopbar";

export default function ChatSessionLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ chatId: string }>;
}) {
  const { chatId } = use(params);
  const router = useRouter();
  const setActiveConversation = useChatStore((s) => s.setActiveConversation);
  const exists = useChatStore((s) => s.conversations.some((c) => c.id === chatId));

  // Đợi zustand persist đọc xong localStorage rồi mới kết luận cuộc trò chuyện có tồn tại hay không
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => {
    setHydrated(useChatStore.persist.hasHydrated());
    return useChatStore.persist.onFinishHydration(() => setHydrated(true));
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    if (exists) setActiveConversation(chatId);
    else router.replace("/chat");
  }, [hydrated, exists, chatId, setActiveConversation, router]);

  if (!hydrated || !exists) return null;

  return (
    <div className="h-dvh flex overflow-hidden">
      <Sidebar />
      <div className="flex-1 flex flex-col overflow-hidden min-w-0">
        <WorkspaceTopbar chatId={chatId} />
        <main className="flex-1 overflow-hidden min-h-0">{children}</main>
      </div>
    </div>
  );
}