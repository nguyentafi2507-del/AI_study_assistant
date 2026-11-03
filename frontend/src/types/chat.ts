export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  document_ids: string[];
  messages: Message[];
  created_at: string;
  updated_at: string;
}

export interface ConversationListItem {
  id: string;
  title: string;
  last_message?: string;
  created_at: string;
  updated_at: string;
  document_count: number;
}
