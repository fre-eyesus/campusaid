"use client";

import { Welcome } from "@/components/dashboard/welcome";
import { RequireAuth } from "@/components/layout/require-auth";

export default function StaffDashboardPage() {
  return (
    <RequireAuth roles={["staff"]}>
      {(user) => (
        <Welcome
          user={user}
          intro="Requests assigned to you and unassigned requests in your department will appear here as the service workflows are released."
        />
      )}
    </RequireAuth>
  );
}
