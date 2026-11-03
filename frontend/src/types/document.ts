export type DocumentStatus = "PENDING" | "PROCESSING" | "READY" | "ERROR";

export interface Document {
  id: string;
  title: string;
  filename: string;
  status: DocumentStatus;
  page_count: number;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentListItem {
  id: string;
  title: string;
  status: DocumentStatus;
  page_count: number;
  created_at: string;
}

export interface DocumentUploadResponse {
  id: string;
  title: string;
  status: DocumentStatus;
  created_at: string;
}
