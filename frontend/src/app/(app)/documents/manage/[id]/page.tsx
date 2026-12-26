"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Download, Pencil, RefreshCw, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";

import { DocumentForm } from "@/components/admin/document-form";
import { RequireDocuments } from "@/components/admin/require-documents";
import { errorMessage, useAction } from "@/components/admin/use-action";
import { ConfirmButton } from "@/components/shared/confirm-button";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { ErrorState, LoadingRows } from "@/components/shared/states";
import { ApprovalBadge, ProcessingBadge } from "@/components/shared/status-badge";
import { Button } from "@/components/ui/button";
import { api, downloadFile } from "@/lib/api";
import { formatBytes, formatDateTime, plural } from "@/lib/format";
import {
  DOCUMENT_CATEGORIES,
  type DocumentChunk,
  type ManagedDocument,
  type ManagedDocumentDetail,
  type Page,
} from "@/lib/types";
import { cn } from "@/lib/utils";

export default function DocumentPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <RequireDocuments>
      <DocumentDetail key={id} id={id} />
    </RequireDocuments>
  );
}

const BACK = { href: "/documents/manage", label: "Manage documents" };

/** Says plainly whether the assistant uses this document, and what to do if it doesn't. */
function UseNotice({ document }: { document: ManagedDocument }) {
  const [tone, text] = ((): [string, ReactNode] => {
    if (document.processing_status === "failed")
      return ["border-destructive/40 bg-destructive/5", document.processing_error];
    if (document.processing_status !== "processed")
      return [
        "border-info/30 bg-info/5",
        document.processing_error ?? "The document is being processed. This page updates itself.",
      ];
    if (document.approval_status === "pending")
      return [
        "border-warning/50 bg-warning/10",
        "Ready for review. Check the extracted text below, then approve it.",
      ];
    if (document.approval_status === "rejected")
      return ["bg-muted", "Not approved, so the assistant doesn't use it."];
    if (!document.is_current_version)
      return ["bg-muted", "Replaced by a newer version, so the assistant doesn't use it."];
    if (!document.is_active) return ["bg-muted", "Deactivated, so the assistant doesn't use it."];
    return ["border-success/40 bg-success/10", "In force. The assistant answers from it."];
  })();
  return (
    <p role="status" className={cn("mb-6 rounded-lg border p-4", tone)}>
      {text}
    </p>
  );
}

function DocumentDetail({ id }: { id: string }) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const url = `/admin/documents/${id}`;
  const {
    data: document,
    error,
    isPending,
    refetch,
  } = useQuery({
    queryKey: ["managed-document", id],
    queryFn: () => api.get<ManagedDocumentDetail>(url),
    refetchInterval: ({ state }) =>
      state.data && ["queued", "processing"].includes(state.data.processing_status) ? 2000 : false,
  });
  const versions = useQuery({
    queryKey: ["document-versions", id],
    queryFn: () => api.get<ManagedDocument[]>(`${url}/versions`),
  });
  const approve = useAction(
    (approval_status: string) => api.patch(`${url}/approval`, { approval_status }),
    "Approval updated.",
  );
  const activate = useAction(
    (is_active: boolean) => api.patch(`${url}/status`, { is_active }),
    "Document updated.",
  );
  const reprocess = useAction(() => api.post(`${url}/process`), "Processing has started.");
  const remove = useAction(async () => {
    await api.delete(url);
    router.replace("/documents/manage");
  }, "Document deleted.");

  if (isPending) return <LoadingRows />;
  if (error) {
    return (
      <>
        <PageHeader title="Document" back={BACK} />
        <ErrorState error={error} onRetry={refetch} />
      </>
    );
  }

  const busy = ["queued", "processing"].includes(document.processing_status);
  const processed = document.processing_status === "processed";
  const inForce =
    processed &&
    document.approval_status === "approved" &&
    document.is_active &&
    document.is_current_version;

  if (editing) {
    return (
      <>
        <PageHeader title="Edit details" back={BACK} />
        <div className="max-w-2xl">
          <DocumentForm
            document={document}
            onCancel={() => setEditing(false)}
            onSaved={() => {
              toast.success("Changes saved.");
              setEditing(false);
            }}
          />
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader
        back={BACK}
        title={document.title}
        description={
          <span className="flex flex-wrap items-center gap-2 text-sm">
            <ProcessingBadge status={document.processing_status} />
            {processed && <ApprovalBadge status={document.approval_status} />}
            Version {document.version}
          </span>
        }
        actions={
          <>
            {processed && document.approval_status !== "approved" && (
              <Button
                size="lg"
                disabled={approve.isPending}
                onClick={() => approve.mutate("approved")}
              >
                Approve
              </Button>
            )}
            {processed && document.approval_status === "pending" && (
              <Button
                size="lg"
                variant="outline"
                disabled={approve.isPending}
                onClick={() => approve.mutate("rejected")}
              >
                Don&apos;t approve
              </Button>
            )}
          </>
        }
      />
      <UseNotice document={document} />
      <div className="mb-6 flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => setEditing(true)}>
          <Pencil aria-hidden /> Edit details
        </Button>
        <Button asChild variant="outline">
          <Link href={`/documents/manage/new?replaces=${id}`}>
            <Upload aria-hidden /> Upload new version
          </Link>
        </Button>
        <Button
          variant="outline"
          onClick={() =>
            downloadFile(`${url}/file`, document.original_filename).catch((e) =>
              toast.error(errorMessage(e)),
            )
          }
        >
          <Download aria-hidden /> Download original
        </Button>
        <Button
          variant="outline"
          disabled={busy || reprocess.isPending}
          onClick={() => reprocess.mutate()}
        >
          <RefreshCw aria-hidden /> Reprocess
        </Button>
        {document.is_active ? (
          <ConfirmButton
            variant="outline"
            title="Deactivate this document?"
            description={
              inForce
                ? "The assistant will stop using it at once. You can activate it again later."
                : "The assistant won't use it until you activate it again."
            }
            confirmLabel="Deactivate"
            onConfirm={() => activate.mutate(false)}
          >
            Deactivate
          </ConfirmButton>
        ) : (
          <Button
            variant="outline"
            disabled={activate.isPending}
            onClick={() => activate.mutate(true)}
          >
            Activate
          </Button>
        )}
        <ConfirmButton
          variant="outline"
          title="Delete this document?"
          description="The file and its extracted text are removed permanently. Past answers keep the passages they quoted. To stop using it for now, deactivate it instead."
          confirmLabel="Delete"
          destructive
          onConfirm={() => remove.mutate()}
        >
          <Trash2 aria-hidden /> Delete
        </ConfirmButton>
      </div>

      <dl className="grid gap-4 rounded-lg border bg-card p-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
        {[
          ["Category", DOCUMENT_CATEGORIES[document.category]],
          ["Academic period", document.academic_period ?? "Not set"],
          ["File", `${document.original_filename} (${formatBytes(document.size_bytes)})`],
          ["Uploaded", `${formatDateTime(document.created_at)} by ${document.uploader.full_name}`],
          ["Pages", document.page_count ?? "Not applicable"],
          ["Passages", document.chunk_count],
        ].map(([label, value]) => (
          <div key={label} className="min-w-0">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
        {document.description && (
          <div className="sm:col-span-2 lg:col-span-3">
            <dt className="text-muted-foreground">Description</dt>
            <dd className="break-words whitespace-pre-wrap">{document.description}</dd>
          </div>
        )}
      </dl>

      {versions.data && versions.data.length > 1 && (
        <section className="mt-8">
          <h2 className="mb-3 text-xl font-semibold">Versions</h2>
          <ul className="divide-y rounded-lg border bg-card">
            {versions.data.map((version) => (
              <li key={version.id} className="flex flex-wrap gap-x-4 gap-y-1 px-4 py-3">
                {version.id === id ? (
                  <span className="font-medium">Version {version.version} (this one)</span>
                ) : (
                  <Link
                    href={`/documents/manage/${version.id}`}
                    className="font-medium text-primary underline-offset-4 hover:underline"
                  >
                    Version {version.version}
                  </Link>
                )}
                <span className="text-muted-foreground">
                  {version.academic_period && `${version.academic_period} · `}
                  {version.is_current_version ? "Current" : "Not current"} ·{" "}
                  {formatDateTime(version.created_at)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {document.chunk_count > 0 && <Passages url={url} count={document.chunk_count} />}
    </>
  );
}

function Passages({ url, count }: { url: string; count: number }) {
  const [page, setPage] = useState(1);
  const { data, error } = useQuery({
    queryKey: ["document-chunks", url, page, count],
    queryFn: () => api.get<Page<DocumentChunk>>(`${url}/chunks?page=${page}&page_size=10`),
    placeholderData: keepPreviousData,
  });
  return (
    <section className="mt-8">
      <h2 className="text-xl font-semibold">Extracted text</h2>
      <p className="mb-3 text-sm text-muted-foreground">
        {plural(count, "passage")} the assistant can quote. Check that the text and sections look
        right.
      </p>
      {error ? (
        <ErrorState error={error} />
      ) : !data ? (
        <LoadingRows />
      ) : (
        <>
          <ol className="grid gap-3">
            {data.items.map((chunk) => (
              <li key={chunk.id} className="rounded-lg border bg-card p-4">
                <p className="text-sm font-medium">
                  {[chunk.section_title, chunk.page_number && `page ${chunk.page_number}`]
                    .filter(Boolean)
                    .join(", ") || `Passage ${chunk.chunk_index + 1}`}
                </p>
                <p className="mt-1.5 text-sm leading-relaxed break-words whitespace-pre-wrap">
                  {chunk.content}
                </p>
              </li>
            ))}
          </ol>
          <Pagination
            page={data.page}
            pageSize={data.page_size}
            total={data.total}
            onPage={setPage}
          />
        </>
      )}
    </section>
  );
}
