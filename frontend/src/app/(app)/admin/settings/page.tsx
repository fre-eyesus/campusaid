"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";

import { NamedItemDialog } from "@/components/admin/named-item-dialog";
import { useAction } from "@/components/admin/use-action";
import { RequireAuth } from "@/components/layout/require-auth";
import { PageHeader } from "@/components/shared/page-header";
import { ErrorState, LoadingRows } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { SettingsView, TranscriptType } from "@/lib/types";

const TYPES = "/admin/transcript-request-types";

export default function SettingsPage() {
  return (
    <RequireAuth roles={["admin"]}>
      {() => (
        <>
          <PageHeader title="Settings" />
          <div className="grid gap-10">
            <RequestTypes />
            <SystemSettings />
          </div>
        </>
      )}
    </RequireAuth>
  );
}

function RequestTypes() {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["transcript-types", "all"],
    queryFn: () => api.get<TranscriptType[]>(TYPES),
  });
  const setActive = useAction(
    ({ id, is_active }: { id: string; is_active: boolean }) =>
      api.patch(`${TYPES}/${id}`, { is_active }),
    "Request type updated.",
  );
  return (
    <section>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">Transcript request types</h2>
          <p className="text-sm text-muted-foreground">
            What students can choose from. Hidden types stay on existing requests.
          </p>
        </div>
        <NamedItemDialog endpoint={TYPES} noun="request type">
          <Button variant="outline">
            <Plus aria-hidden /> New type
          </Button>
        </NamedItemDialog>
      </div>
      {isPending ? (
        <LoadingRows rows={3} />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : (
        <ul className="divide-y rounded-lg border bg-card">
          {data.map((type) => (
            <li
              key={type.id}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3 px-4 py-3.5"
            >
              <div className="min-w-0">
                <p className="font-medium break-words">
                  {type.name}
                  {!type.is_active && (
                    <span className="ml-2 rounded border px-1.5 py-0.5 text-xs text-muted-foreground">
                      Hidden
                    </span>
                  )}
                </p>
                <p className="text-sm break-words text-muted-foreground">{type.description}</p>
              </div>
              <div className="flex gap-2">
                <NamedItemDialog endpoint={TYPES} noun="request type" item={type}>
                  <Button variant="outline" aria-label={`Edit ${type.name}`}>
                    Edit
                  </Button>
                </NamedItemDialog>
                <Button
                  variant="outline"
                  aria-label={`${type.is_active ? "Hide" : "Show"} ${type.name}`}
                  disabled={setActive.isPending}
                  onClick={() => setActive.mutate({ id: type.id, is_active: !type.is_active })}
                >
                  {type.is_active ? "Hide" : "Show"}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function SystemSettings() {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<SettingsView>("/admin/settings"),
  });
  return (
    <section>
      <h2 className="text-xl font-semibold">System</h2>
      <p className="mb-3 text-sm text-muted-foreground">
        Set on the server through environment variables, so they can only be viewed here.
      </p>
      {isPending ? (
        <LoadingRows rows={3} />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : (
        <>
          {(data.llm_provider === "fake" || data.embedding_provider === "fake") && (
            <p className="mb-3 rounded-lg border border-warning/50 bg-warning/10 p-4">
              <strong className="font-medium">The assistant is in offline demo mode.</strong> It
              matches words instead of using a real AI model.
            </p>
          )}
          <dl className="grid gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-2">
            {[
              ["Language model", `${data.llm_model} (${data.llm_provider})`],
              ["Embedding model", `${data.embedding_model} (${data.embedding_provider})`],
              ["Passages per question", data.rag_top_k],
              ["Minimum similarity", data.rag_similarity_threshold],
              [
                "Passage size",
                `${data.chunk_size_tokens} tokens, ${data.chunk_overlap_tokens} shared`,
              ],
              [
                "Upload limits",
                `Documents ${data.max_upload_mb} MB, attachments ${data.max_attachment_mb} MB`,
              ],
            ].map(([label, value]) => (
              <div key={label} className="bg-card px-4 py-3">
                <dt className="text-sm text-muted-foreground">{label}</dt>
                <dd className="font-medium break-words">{value}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </section>
  );
}
