"use client";

import type { ReactNode } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { RequireAuth } from "@/components/layout/require-auth";

export function AppFrame({ children }: { children: ReactNode }) {
  return <RequireAuth>{(user) => <AppShell user={user}>{children}</AppShell>}</RequireAuth>;
}
