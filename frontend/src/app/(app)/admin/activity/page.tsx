"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ScrollText } from "lucide-react";
import Link from "next/link";

import { ACTIONS, describe } from "@/components/admin/audit-labels";
import { RequireAuth } from "@/components/layout/require-auth";
import { FilterSelect } from "@/components/shared/fields";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { api } from "@/lib/api";
import { formatDateTime, toQuery } from "@/lib/format";
import { requestPath, type AuditEntry, type Page } from "@/lib/types";
import { useFilters } from "@/lib/use-filters";

export default function ActivityPage() {
  return <RequireAuth roles={["admin"]}>{() => <ActivityLog />}</RequireAuth>;
}

function targetHref({ entity_type: type, entity_id: id, action }: AuditEntry): string | null {
  if (!id || action.endsWith(".deleted")) return null;
  if (type === "inquiry" || type === "transcript") return requestPath(type, id);
  if (type === "document") return `/documents/manage/${id}`;
  return null;
}

function ActivityLog() {
  const filters = useFilters();
  const action = filters.get("action");
  const query = toQuery({ page: filters.page, page_size: 30, action });
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["audit", query],
    queryFn: () => api.get<Page<AuditEntry>>(`/admin/audit-logs${query}`),
    placeholderData: keepPreviousData,
  });
  return (
    <>
      <PageHeader
        title="Activity log"
        description="A permanent record. Entries can't be changed or deleted."
        actions={
          <FilterSelect
            label="Action"
            all="All actions"
            value={action}
            options={ACTIONS}
            onChange={(value) => filters.set({ action: value })}
          />
        }
      />
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : data.items.length === 0 ? (
        <EmptyState icon={ScrollText} title="No activity of this kind" />
      ) : (
        <>
          <ul className="divide-y rounded-lg border bg-card">
            {data.items.map((entry) => {
              const href = targetHref(entry);
              const details = describe(entry);
              return (
                <li
                  key={entry.id}
                  className="grid gap-x-6 gap-y-0.5 px-4 py-3 sm:grid-cols-[1fr_auto]"
                >
                  <p className="min-w-0 break-words">
                    <span className="font-medium">{entry.user?.full_name ?? "System"}</span>
                    <span className="text-muted-foreground"> · </span>
                    {ACTIONS[entry.action] ?? entry.action}
                    {href && (
                      <>
                        {" "}
                        <Link
                          href={href}
                          className="text-sm font-medium text-primary underline-offset-4 hover:underline"
                        >
                          View
                        </Link>
                      </>
                    )}
                  </p>
                  <p className="text-sm text-muted-foreground sm:text-right">
                    <time dateTime={entry.created_at}>{formatDateTime(entry.created_at)}</time>
                    {entry.ip_address && ` · ${entry.ip_address}`}
                  </p>
                  {details && (
                    <p className="min-w-0 text-sm break-words text-muted-foreground sm:col-span-2">
                      {details}
                    </p>
                  )}
                </li>
              );
            })}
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
