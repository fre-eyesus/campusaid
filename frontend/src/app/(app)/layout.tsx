"use client";

import { AppShell } from "@/components/layout/app-shell";
import { RequireAuth } from "@/components/layout/require-auth";

export default function AppLayout({ children }: LayoutProps<"/">) {
  return <RequireAuth>{(user) => <AppShell user={user}>{children}</AppShell>}</RequireAuth>;
}
