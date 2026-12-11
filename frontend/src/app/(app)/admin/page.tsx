"use client";

import { Welcome } from "@/components/dashboard/welcome";
import { RequireAuth } from "@/components/layout/require-auth";

export default function AdminDashboardPage() {
  return (
    <RequireAuth roles={["admin"]}>
      {(user) => (
        <Welcome
          user={user}
          intro="From here you'll manage users, departments, documents, and requests as each administration area is released."
        />
      )}
    </RequireAuth>
  );
}
