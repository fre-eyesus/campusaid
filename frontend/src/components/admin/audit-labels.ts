import type { AuditEntry } from "@/lib/types";

/** Plain-language names for recorded actions. */
export const ACTIONS: Record<string, string> = {
  "auth.login_succeeded": "Signed in",
  "auth.login_failed": "Failed sign-in",
  "auth.logout": "Signed out",
  "auth.registered": "Registered",
  "auth.password_reset_requested": "Requested a password reset",
  "auth.password_reset_completed": "Reset their password",
  "auth.password_changed": "Changed their password",
  "auth.refresh_token_reuse_detected": "Possible stolen session, signed out",
  "user.profile_updated": "Updated their profile",
  "user.created": "Created an account",
  "user.updated": "Updated an account",
  "user.role_changed": "Changed a role",
  "user.activated": "Activated an account",
  "user.deactivated": "Deactivated an account",
  "department.created": "Created a department",
  "department.updated": "Updated a department",
  "department.deleted": "Deleted a department",
  "transcript_request_type.created": "Created a request type",
  "transcript_request_type.updated": "Updated a request type",
  "request.submitted": "Submitted a request",
  "request.updated": "Edited a request",
  "request.responded": "Replied to a request",
  "request.status_changed": "Changed a request's status",
  "request.assigned": "Assigned a request",
  "document.uploaded": "Uploaded a document",
  "document.updated": "Edited a document",
  "document.approved": "Approved a document",
  "document.rejected": "Declined a document",
  "document.activated": "Activated a document",
  "document.deactivated": "Deactivated a document",
  "document.reprocess_requested": "Asked to reprocess a document",
  "document.processed": "Processed a document",
  "document.processing_failed": "Document processing failed",
  "document.deleted": "Deleted a document",
};

const text = (value: unknown): string =>
  Array.isArray(value) ? value.map(text).join(", ") : String(value).replaceAll("_", " ").trim();

/** A short summary of the recorded details, leaving out bare IDs. */
export function describe({ details }: AuditEntry): string {
  const isId = (value: unknown) => typeof value === "string" && /^[0-9a-f-]{36}$/.test(value);
  const { from, to, ...rest } = details;
  const parts = Object.entries(rest)
    .filter(([, value]) => value !== null && value !== false && !isId(value))
    .map(([key, value]) => (value === true ? text(key) : `${text(key)}: ${text(value)}`));
  if (from && to && !isId(from) && !isId(to)) parts.unshift(`${text(from)} → ${text(to)}`);
  return parts.join(" · ");
}
