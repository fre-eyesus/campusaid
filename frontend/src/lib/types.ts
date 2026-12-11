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
