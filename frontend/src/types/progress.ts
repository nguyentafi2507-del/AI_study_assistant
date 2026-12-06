export interface ProgressSummary {
  current_streak: number;
  longest_streak: number;
  studied_today: boolean;
  total_minutes: number;
  total_quizzes: number;
  avg_quiz_percent: number | null;
  total_cards: number;
  mastered_cards: number;
  due_cards_count: number;
}

export interface DailyStudy {
  date: string;
  minutes: number;
}

export interface LeitnerBox {
  box: number;
  count: number;
}

export interface DueCard {
  card_id: string;
  front: string;
  set_title: string;
  conversation_id: string;
  box: number;
  next_review_at: string;
}

export interface HistoryItem {
  kind: "quiz" | "session";
  activity_type: string;
  title: string;
  detail: string | null;
  duration_seconds: number;
  occurred_at: string;
  conversation_id: string | null;
}

export interface ProgressDashboard {
  summary: ProgressSummary;
  daily: DailyStudy[];
  leitner: LeitnerBox[];
  due_cards: DueCard[];
  history: HistoryItem[];
}

export type ActivityType = "quiz" | "flashcards" | "reading" | "summary" | "learning_path" | "chat";