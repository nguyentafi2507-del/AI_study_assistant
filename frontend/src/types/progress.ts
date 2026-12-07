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
  total_paths?: number;
  completed_steps?: number;
  total_steps?: number;
  mastery_percent?: number;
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

export interface QuizAttemptTrend {
  quiz_id: string;
  title: string;
  score: number;
  total_questions: number;
  percent: number;
  duration_seconds: number;
  attempted_at: string;
}

export interface QuizPerformance {
  total_attempts: number;
  avg_percent: number | null;
  best_percent: number | null;
  pass_rate: number | null;
  recent_attempts: QuizAttemptTrend[];
}

export interface ActivityBreakdownItem {
  activity_type: string;
  minutes: number;
  percent: number;
  sessions: number;
}

export interface LearningPathProgressItem {
  id: string;
  title: string;
  goal: string;
  status: string;
  completed_steps: number;
  total_steps: number;
  progress_percent: number;
  next_step_topic: string | null;
}

export interface TopicMasteryItem {
  title: string;
  source: "flashcards" | "quiz" | "learning_path" | string;
  mastery_percent: number;
  detail: string;
}

export interface KnowledgeMastery {
  overall_percent: number;
  level_label: string;
  topics: TopicMasteryItem[];
}

export interface WeaknessItem {
  category: "quiz" | "flashcard" | "learning_path" | string;
  title: string;
  detail: string;
  severity: "high" | "medium" | "low" | string;
  action_label: string;
  action_slug: string;
}

export interface ProgressDashboard {
  summary: ProgressSummary;
  daily: DailyStudy[];
  leitner: LeitnerBox[];
  due_cards: DueCard[];
  history: HistoryItem[];
  quiz_performance?: QuizPerformance;
  activity_breakdown?: ActivityBreakdownItem[];
  learning_paths?: LearningPathProgressItem[];
  knowledge_mastery?: KnowledgeMastery;
  weaknesses?: WeaknessItem[];
}

export type ActivityType = "quiz" | "flashcards" | "reading" | "summary" | "learning_path" | "chat";
