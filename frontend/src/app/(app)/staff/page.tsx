"use client";

import { StaffDashboard } from "@/components/dashboard/staff-dashboard";
import { RequireAuth } from "@/components/layout/require-auth";

export default function StaffDashboardPage() {
  return <RequireAuth roles={["staff"]}>{(user) => <StaffDashboard user={user} />}</RequireAuth>;
}
