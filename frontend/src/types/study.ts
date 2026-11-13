export interface QuizQuestion {
  id: string;
  question_text: string;
  question_type: "MCQ" | "OPEN";
  options: string[] | null;
  correct_answer: string;
  explanation: string | null;
}

export interface Quiz {
  id: string;
  conversation_id: string;
  document_id: string | null;
  title: string;
  difficulty: "easy" | "medium" | "hard";
  questions: QuizQuestion[];
  created_at: string;
}

export interface Flashcard {
  id: string;
  front: string;
  back: string;
  mnemonic_hint: string | null;
  box: number;
  next_review_at: string;
}

export interface FlashcardSet {
  id: string;
  conversation_id: string;
  document_id: string | null;
  title: string;
  cards: Flashcard[];
  created_at: string;
}

export interface LearningStep {
  id: string;
  step_index: number;
  topic: string;
  description: string | null;
  objectives: string[] | null;
  lesson_content: string | null;
  estimated_duration_minutes: number;
  is_completed: boolean;
  completed_at: string | null;
}

export interface LearningPath {
  id: string;
  conversation_id: string;
  title: string;
  goal: string;
  deadline: string | null;
  document_ids: string[] | null;
  allow_external: boolean;
  status: "active" | "completed" | "archived";
  steps: LearningStep[];
  created_at: string;
}