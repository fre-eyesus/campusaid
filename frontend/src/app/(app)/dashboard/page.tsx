"use client";

import { Welcome } from "@/components/dashboard/welcome";
import { RequireAuth } from "@/components/layout/require-auth";

export default function StudentDashboardPage() {
  return (
    <RequireAuth roles={["student"]}>
      {(user) => (
        <Welcome
          user={user}
          intro="This is your CampusAid home. The academic assistant, course-registration inquiries, and transcript requests will appear here as they are released."
        />
      )}
    </RequireAuth>
  );
}
