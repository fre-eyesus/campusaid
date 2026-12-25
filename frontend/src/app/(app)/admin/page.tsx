"use client";

import { AdminDashboard } from "@/components/dashboard/admin-dashboard";
import { RequireAuth } from "@/components/layout/require-auth";

export default function AdminDashboardPage() {
  return <RequireAuth roles={["admin"]}>{() => <AdminDashboard />}</RequireAuth>;
}
