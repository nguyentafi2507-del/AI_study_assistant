"use client";

import { use, useEffect } from "react";
import { useChatStore } from "@/store/chatStore";

export default function ChatSessionLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ chatId: string }>;
}) {
  const { chatId } = use(params);
  const setActiveConversation = useChatStore((s) => s.setActiveConversation);

  useEffect(() => {
    setActiveConversation(chatId);
  }, [chatId, setActiveConversation]);

  return <>{children}</>;
}