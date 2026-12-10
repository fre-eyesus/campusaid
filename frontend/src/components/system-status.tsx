"use client";

import { useEffect, useState } from "react";
import { CircleCheck, CircleAlert, LoaderCircle } from "lucide-react";

import { api, ApiError, type HealthResponse } from "@/lib/api";

type State =
  | { kind: "loading" }
  | { kind: "ok"; health: HealthResponse }
  | { kind: "degraded"; message: string }
  | { kind: "error"; message: string };

/** Live service status, read from GET /api/v1/health through the frontend proxy. */
export function SystemStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    api
      .get<HealthResponse>("/health")
      .then((health) => {
        if (!cancelled) setState({ kind: "ok", health });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.status === 503) {
          setState({ kind: "degraded", message: "Some services are unavailable." });
        } else {
          setState({
            kind: "error",
            message: error instanceof ApiError ? error.message : "Status unavailable.",
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div role="status" aria-live="polite" className="flex items-center gap-2 text-sm">
      {state.kind === "loading" && (
        <>
          <LoaderCircle className="size-4 animate-spin text-muted-foreground" aria-hidden />
          <span className="text-muted-foreground">Checking service status…</span>
        </>
      )}
      {state.kind === "ok" && (
        <>
          <CircleCheck className="size-4 text-success" aria-hidden />
          <span>
            All systems operational
            <span className="text-muted-foreground"> · API v{state.health.version}</span>
          </span>
        </>
      )}
      {(state.kind === "degraded" || state.kind === "error") && (
        <>
          <CircleAlert className="size-4 text-destructive" aria-hidden />
          <span>{state.message}</span>
        </>
      )}
    </div>
  );
}
