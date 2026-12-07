export type DocumentStatus =
  | "PENDING"
  | "EXTRACTING"
  | "CLASSIFYING"
  | "AWAITING_APPROVAL"
  | "CLASSIFICATION_FAILED"
  | "PROCESSING"
  | "READY"
  | "REJECTED"
  | "ERROR";

export type DocumentClassification = "RELEVANT" | "POSSIBLY_RELEVANT" | "IRRELEVANT";
export type DocumentApprovalStatus = "PENDING" | "APPROVED" | "REJECTED";

export interface Document {
  id: string;
  title: string;
  filename?: string;
  status: DocumentStatus;
  approval_status?: DocumentApprovalStatus;
  page_count: number;
  conversation_id?: string | null;
  error_message?: string | null;
  classification?: DocumentClassification | null;
  relevance_score?: number | null;
  detected_topics?: string[] | null;
  classification_explanation?: string | null;
  suggested_workspace_id?: string | null;
  suggested_workspace_name?: string | null;
  created_at: string;
  updated_at?: string;
}

export interface DocumentListItem extends Document {}

export interface DocumentUploadResponse {
  id: string;
  title: string;
  status: DocumentStatus;
  approval_status?: DocumentApprovalStatus;
  created_at: string;
}
