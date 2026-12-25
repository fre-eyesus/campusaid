"use client";

import { Bell, CheckCheck } from "lucide-react";
import Link from "next/link";

import { notificationHref, useMarkRead, useNotifications } from "@/components/layout/notifications";
import { FilterSelect } from "@/components/shared/fields";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { formatDateTime } from "@/lib/format";
import { useFilters } from "@/lib/use-filters";
import { cn } from "@/lib/utils";

export default function NotificationsPage() {
  const filters = useFilters();
  const unreadOnly = filters.get("show") === "unread";
  const { data, error, isPending, refetch } = useNotifications(filters.page, unreadOnly);
  const markRead = useMarkRead();

  return (
    <>
      <PageHeader
        title="Notifications"
        actions={
          <>
            <FilterSelect
              label="Show"
              all="All notifications"
              value={filters.get("show")}
              options={{ unread: "Unread only" }}
              onChange={(show) => filters.set({ show })}
            />
            <Button
              variant="outline"
              size="lg"
              disabled={!data?.unread_count || markRead.isPending}
              onClick={() => markRead.mutate("all")}
            >
              <CheckCheck aria-hidden /> Mark all as read
            </Button>
          </>
        }
      />
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={Bell}
          title={unreadOnly ? "No unread notifications" : "No notifications yet"}
        >
          We&apos;ll tell you here when something changes.
        </EmptyState>
      ) : (
        <>
          <ul className="divide-y overflow-hidden rounded-lg border bg-card">
            {data.items.map((item) => {
              const href = notificationHref(item);
              return (
                <li
                  key={item.id}
                  className={cn("flex gap-3 px-4 py-3.5", !item.is_read && "bg-accent/40")}
                >
                  <span
                    aria-hidden
                    className={cn(
                      "mt-2 size-2 shrink-0 rounded-full",
                      item.is_read ? "bg-transparent" : "bg-primary",
                    )}
                  />
                  <div className="min-w-0 flex-1">
                    <p className={cn("break-words", !item.is_read && "font-medium")}>
                      {!item.is_read && <span className="sr-only">Unread: </span>}
                      {item.title}
                    </p>
                    <p className="mt-0.5 text-sm break-words text-muted-foreground">
                      {item.message}
                    </p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                      <time dateTime={item.created_at} className="text-muted-foreground">
                        {formatDateTime(item.created_at)}
                      </time>
                      {href && (
                        <Link
                          href={href}
                          onClick={() => !item.is_read && markRead.mutate(item.id)}
                          className="font-medium text-primary underline-offset-4 hover:underline"
                        >
                          Open
                          <span className="sr-only">: {item.title}</span>
                        </Link>
                      )}
                      {!item.is_read && (
                        <button
                          type="button"
                          onClick={() => markRead.mutate(item.id)}
                          className="font-medium text-primary underline-offset-4 hover:underline"
                        >
                          Mark as read
                          <span className="sr-only">: {item.title}</span>
                        </button>
                      )}
                    </div>
                  </div>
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
