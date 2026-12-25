"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Library } from "lucide-react";

import { FilterSelect, SearchBox } from "@/components/shared/fields";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { api } from "@/lib/api";
import { toQuery } from "@/lib/format";
import { DOCUMENT_CATEGORIES, type LibraryDocument, type Page } from "@/lib/types";
import { useFilters } from "@/lib/use-filters";

export default function LibraryPage() {
  const filters = useFilters();
  const q = filters.get("q");
  const category = filters.get("category");
  const query = toQuery({ page: filters.page, q, category });
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["library", query],
    queryFn: () => api.get<Page<LibraryDocument>>(`/documents${query}`),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <PageHeader
        title="Official documents"
        description="The regulations and guides currently in force. The AI assistant answers only from these."
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox
          label="Search documents"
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
      </div>
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={Library}
          title={q || category ? "No documents match" : "No documents have been published yet"}
        />
      ) : (
        <>
          <ul className="divide-y rounded-lg border bg-card">
            {data.items.map((document) => (
              <li key={document.id} className="px-4 py-3.5">
                <p className="font-medium break-words">{document.title}</p>
                <p className="mt-0.5 text-sm text-muted-foreground">
                  {DOCUMENT_CATEGORIES[document.category]}
                  {document.academic_period && ` · ${document.academic_period}`} · Version{" "}
                  {document.version}
                </p>
                {document.description && (
                  <p className="mt-1.5 text-sm break-words">{document.description}</p>
                )}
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
