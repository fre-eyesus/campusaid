"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Archive, ChevronRight, FileStack, Upload } from "lucide-react";
import Link from "next/link";

import { RequireDocuments } from "@/components/admin/require-documents";
import { FilterSelect, SearchBox } from "@/components/shared/fields";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { ApprovalBadge, ProcessingBadge, Tag } from "@/components/shared/status-badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { formatDate, toQuery } from "@/lib/format";
import { DOCUMENT_CATEGORIES, type ManagedDocument, type Page } from "@/lib/types";
import { useFilters } from "@/lib/use-filters";

export default function ManageDocumentsPage() {
  return (
    <RequireDocuments>
      <DocumentList />
    </RequireDocuments>
  );
}

function DocumentList() {
  const filters = useFilters();
  const [q, category, processing, approval] = [
    "q",
    "category",
    "processing_status",
    "approval_status",
  ].map(filters.get);
  const query = toQuery({
    page: filters.page,
    q,
    category,
    processing_status: processing,
    approval_status: approval,
  });
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["managed-documents", query],
    queryFn: () => api.get<Page<ManagedDocument>>(`/admin/documents${query}`),
    placeholderData: keepPreviousData,
    // Follow documents that are still being processed.
    refetchInterval: ({ state }) =>
      state.data?.items.some((d) => ["queued", "processing"].includes(d.processing_status))
        ? 3000
        : false,
  });
  return (
    <>
      <PageHeader
        title="Manage documents"
        description="The assistant uses a document only once it has been processed and approved."
        actions={
          <Button asChild size="lg">
            <Link href="/documents/manage/new">
              <Upload aria-hidden /> Upload document
            </Link>
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox
          label="Search title or file name"
          value={q}
          onChange={(value) => filters.set({ q: value })}
        />
        <FilterSelect
          label="Category"
          all="All categories"
          value={category}
          options={DOCUMENT_CATEGORIES}
          onChange={(value) => filters.set({ category: value })}
        />
        <FilterSelect
          label="Processing"
          all="Any processing"
          value={processing}
          options={{
            queued: "Queued",
            processing: "Processing",
            processed: "Processed",
            failed: "Failed",
          }}
          onChange={(value) => filters.set({ processing_status: value })}
        />
        <FilterSelect
          label="Approval"
          all="Any approval"
          value={approval}
          options={{ pending: "Needs approval", approved: "Approved", rejected: "Not approved" }}
          onChange={(value) => filters.set({ approval_status: value })}
        />
      </div>
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={FileStack}
          title={query ? "No documents match" : "No documents uploaded yet"}
        />
      ) : (
        <>
          <ul className="divide-y overflow-hidden rounded-lg border bg-card">
            {data.items.map((document) => (
              <li key={document.id}>
                <Link
                  href={`/documents/manage/${document.id}`}
                  className="flex items-center gap-3 px-4 py-3.5 transition-colors hover:bg-accent/60 focus-visible:bg-accent focus-visible:outline-none"
                >
                  <div className="flex min-w-0 flex-1 flex-wrap items-center justify-between gap-x-4 gap-y-2">
                    <div className="min-w-0">
                      <p className="font-medium break-words">{document.title}</p>
                      <p className="mt-0.5 text-sm text-muted-foreground">
                        {DOCUMENT_CATEGORIES[document.category]} · Version {document.version}
                        {!document.is_active && " · Deactivated"} ·{" "}
                        {formatDate(document.created_at)}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {document.processing_status !== "processed" ? (
                        <ProcessingBadge status={document.processing_status} />
                      ) : document.approval_status === "approved" &&
                        !document.is_current_version ? (
                        <Tag icon={Archive}>Replaced</Tag>
                      ) : (
                        <ApprovalBadge status={document.approval_status} />
                      )}
                    </div>
                  </div>
                  <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
          <Pagination
            page={data.page}
            pageSize={data.page_size}
            total={data.total}
            onPage={(page) => filters.set({ page: String(page) })}
          />
        </>
      )}
    </>
  );
}
