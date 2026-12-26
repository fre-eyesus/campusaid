"use client";

import { StudentDashboard } from "@/components/dashboard/student-dashboard";
import { RequireAuth } from "@/components/layout/require-auth";

export default function StudentDashboardPage() {
  return (
    <RequireAuth roles={["student"]}>{(user) => <StudentDashboard user={user} />}</RequireAuth>
  );
}
