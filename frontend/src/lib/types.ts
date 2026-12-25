export type Role = "student" | "staff" | "admin";

export type DepartmentRef = { id: string; name: string };

export type User = {
  id: string;
  full_name: string;
  email: string;
  student_id: string | null;
  role: Role;
  department: DepartmentRef | null;
  is_active: boolean;
  can_manage_documents: boolean;
  last_login_at: string | null;
  created_at: string;
};

export type Department = {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
};

export type SessionResponse = { user: User };
export type MessageResponse = { message: string };

export const ROLE_LABELS: Record<Role, string> = {
  student: "Student",
  staff: "Department staff",
  admin: "Administrator",
};

/** Where each role lands after signing in. */
export function homePathFor(role: Role): string {
  return role === "admin" ? "/admin" : role === "staff" ? "/staff" : "/dashboard";
}

/** Only allow same-site relative paths as post-login redirects (no open redirects). */
export function safeNextPath(next: string | null | undefined): string | null {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return null;
  }
  return next;
}

// ---- Shared ----

export type Page<T> = { items: T[]; page: number; page_size: number; total: number };

export type Notification = {
  id: string;
  title: string;
  message: string;
  type: string;
  related_entity_type: string | null;
  related_entity_id: string | null;
  is_read: boolean;
  created_at: string;
};
export type NotificationPage = Page<Notification> & { unread_count: number };

// ---- Requests ----

export type RequestKind = "inquiry" | "transcript";

export const INQUIRY_CATEGORIES = {
  course_eligibility: "Course eligibility",
  credit_hour_limitations: "Credit-hour limitations",
  prerequisite_requirements: "Prerequisite requirements",
  course_withdrawal: "Course withdrawal",
  course_repetition: "Course repetition",
  academic_regulations: "Academic regulations",
  other: "Other",
} as const;
export type InquiryCategory = keyof typeof INQUIRY_CATEGORIES;

export const REQUEST_STATUSES = {
  submitted: "Submitted",
  under_review: "Under review",
  waiting_for_student: "Waiting for student",
  approved: "Approved",
  ready_for_collection: "Ready for collection",
  resolved: "Resolved",
  completed: "Completed",
  rejected: "Rejected",
} as const;
export type RequestStatus = keyof typeof REQUEST_STATUSES;

export const STATUSES_BY_KIND: Record<RequestKind, RequestStatus[]> = {
  inquiry: ["submitted", "under_review", "waiting_for_student", "resolved", "rejected"],
  transcript: [
    "submitted",
    "under_review",
    "waiting_for_student",
    "approved",
    "ready_for_collection",
    "completed",
    "rejected",
  ],
};

export const CLOSED_STATUSES: readonly RequestStatus[] = ["resolved", "completed", "rejected"];

export type PersonRef = { id: string; full_name: string; role: Role };
export type StudentRef = {
  id: string;
  full_name: string;
  student_id: string | null;
  email: string;
};

type RequestBase = {
  id: string;
  status: RequestStatus;
  created_at: string;
  updated_at: string;
  // Present for staff and administrators only.
  student?: StudentRef;
  assigned_staff?: PersonRef | null;
};

export type Inquiry = RequestBase & {
  title: string;
  category: InquiryCategory;
  description: string;
  attachment_filename: string | null;
  attachment_size_bytes: number | null;
};

export type TranscriptType = {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
};

export type Transcript = RequestBase & {
  request_type: { id: string; name: string };
  full_name: string;
  student_number: string;
  department_name: string;
  program: string;
  year_of_study: number;
  purpose: string;
  additional_information: string | null;
  completion_notes: string | null;
};

export type RequestReply = {
  id: string;
  author: PersonRef;
  message: string;
  documents: { document_id: string | null; title: string }[];
  created_at: string;
  is_internal?: boolean;
};

export type StatusChange = {
  previous_status: RequestStatus | null;
  new_status: RequestStatus;
  note: string | null;
  actor: PersonRef;
  created_at: string;
};

export type RequestActivity = {
  responses: RequestReply[];
  history: StatusChange[];
  allowed_statuses?: RequestStatus[];
};
export type InquiryDetail = Inquiry & RequestActivity;
export type TranscriptDetail = Transcript & RequestActivity;

export type RequestSummary = {
  kind: RequestKind;
  id: string;
  title: string;
  status: RequestStatus;
  student_name: string;
  created_at: string;
  updated_at: string;
};

export const KIND_LABELS: Record<RequestKind, string> = {
  inquiry: "Course inquiry",
  transcript: "Transcript request",
};

export function requestPath(kind: RequestKind, id: string): string {
  return kind === "inquiry" ? `/inquiries/${id}` : `/transcripts/${id}`;
}

// ---- Assistant ----

export type Conversation = { id: string; title: string; created_at: string; updated_at: string };

export type Citation = {
  label: string;
  document_id: string | null;
  chunk_id: string | null;
  document_title: string;
  page_number: number | null;
  section_title: string | null;
  excerpt: string;
  is_current: boolean;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  is_refusal: boolean;
  conflict: boolean;
  citations: Citation[];
  created_at: string;
};
export type ConversationDetail = Conversation & { messages: ChatMessage[] };
export type AskResponse = {
  conversation: Conversation;
  question: ChatMessage;
  answer: ChatMessage;
};

// ---- Documents ----

export const DOCUMENT_CATEGORIES = {
  academic_regulations: "Academic regulations",
  course_registration: "Course registration",
  grading: "Grading",
  transcripts_records: "Transcripts and records",
  student_services: "Student services",
  other: "Other",
} as const;
export type DocumentCategory = keyof typeof DOCUMENT_CATEGORIES;

export type LibraryDocument = {
  id: string;
  title: string;
  description: string | null;
  category: DocumentCategory;
  academic_period: string | null;
  version: number;
};

export type ProcessingStatus = "queued" | "processing" | "processed" | "failed";
export type ApprovalStatus = "pending" | "approved" | "rejected";

export type ManagedDocument = LibraryDocument & {
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  page_count: number | null;
  is_current_version: boolean;
  approval_status: ApprovalStatus;
  processing_status: ProcessingStatus;
  processing_error: string | null;
  processed_at: string | null;
  is_active: boolean;
  uploader: { id: string; full_name: string };
  created_at: string;
  updated_at: string;
};
export type ManagedDocumentDetail = ManagedDocument & { chunk_count: number };

export type DocumentChunk = {
  id: string;
  chunk_index: number;
  content: string;
  page_number: number | null;
  section_title: string | null;
  token_count: number;
};

// ---- Dashboards and administration ----

export type StudentDashboard = {
  open_requests: number;
  waiting_for_you: number;
  unread_notifications: number;
  recent_requests: RequestSummary[];
};

export type StaffDashboard = {
  assigned_to_you: number;
  unassigned: number;
  waiting_for_student: number;
  to_do: RequestSummary[];
};

export type AdminDashboard = {
  students: number;
  staff: number;
  documents: number;
  active_documents: number;
  documents_to_review: number;
  failed_documents: number;
  inquiries: number;
  transcript_requests: number;
  pending_requests: number;
  unassigned_requests: number;
  recent_requests: RequestSummary[];
};

export type AuditEntry = {
  id: string;
  user: { id: string; full_name: string } | null;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
};

export type SettingsView = {
  llm_provider: string;
  llm_model: string;
  embedding_provider: string;
  embedding_model: string;
  rag_top_k: number;
  rag_similarity_threshold: number;
  chunk_size_tokens: number;
  chunk_overlap_tokens: number;
  max_upload_mb: number;
  max_attachment_mb: number;
};

export function canManageDocuments(user: User): boolean {
  return user.role === "admin" || (user.role === "staff" && user.can_manage_documents);
}
