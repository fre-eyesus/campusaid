"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { toQuery } from "@/lib/format";
import { requestPath, type Notification, type NotificationPage } from "@/lib/types";

const KEY = ["notifications"] as const;

export function useNotifications(page: number, unreadOnly: boolean, pageSize = 20) {
  return useQuery({
    queryKey: [...KEY, { page, unreadOnly, pageSize }],
    queryFn: () =>
      api.get<NotificationPage>(
        `/notifications${toQuery({ page, page_size: pageSize, unread_only: unreadOnly })}`,
      ),
    refetchInterval: 60_000,
  });
}

export function useMarkRead() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string | "all") =>
      api.patch<unknown>(id === "all" ? "/notifications/read-all" : `/notifications/${id}/read`),
    onSettled: () => client.invalidateQueries({ queryKey: KEY }),
  });
}

/** The page a notification is about, if there is one. */
export function notificationHref({
  related_entity_type: type,
  related_entity_id: id,
}: Notification): string | null {
  if (!id) return null;
  if (type === "inquiry" || type === "transcript") return requestPath(type, id);
  if (type === "document") return `/documents/manage/${id}`;
  return null;
}

export function NotificationBell() {
  const { data } = useNotifications(1, true, 1);
  const unread = data?.unread_count ?? 0;
  return (
    <Button asChild variant="ghost" size="icon" className="relative size-10">
      <Link
        href="/notifications"
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
      >
        <Bell className="size-5" aria-hidden />
        {unread > 0 && (
          <span
            aria-hidden
            className="absolute top-1 right-0.5 grid h-4.5 min-w-4.5 place-items-center rounded-full bg-destructive px-1 text-[0.65rem] font-semibold text-white"
          >
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </Link>
    </Button>
  );
}
