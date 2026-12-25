"use client";

import type { ReactNode } from "react";

import { RequireAuth } from "@/components/layout/require-auth";
import { EmptyState } from "@/components/shared/states";
import { canManageDocuments } from "@/lib/types";
import { Lock } from "lucide-react";

/** For administrators, and staff who were given document permission. */
export function RequireDocuments({ children }: { children: ReactNode }) {
  return (
    <RequireAuth roles={["staff", "admin"]}>
      {(user) =>
        canManageDocuments(user) ? (
          children
        ) : (
          <EmptyState icon={Lock} title="You don't have access to document management">
            An administrator can give your account this permission.
          </EmptyState>
        )
      }
    </RequireAuth>
  );
}
