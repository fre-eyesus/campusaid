import { ChevronRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { StatusBadge } from "@/components/shared/status-badge";
import { formatDate } from "@/lib/format";
import { KIND_LABELS, requestPath, type RequestStatus, type RequestSummary } from "@/lib/types";

export function RequestRow({
  href,
  title,
  details,
  status,
  forStudent,
}: {
  href: string;
  title: string;
  details: ReactNode;
  status: RequestStatus;
  forStudent: boolean;
}) {
  return (
    <li>
      <Link
        href={href}
        className="flex items-center gap-3 px-4 py-3.5 transition-colors hover:bg-accent/60 focus-visible:bg-accent focus-visible:outline-none"
      >
        <div className="flex min-w-0 flex-1 flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div className="min-w-0">
            <p className="font-medium break-words">{title}</p>
            <p className="mt-0.5 text-sm text-muted-foreground">{details}</p>
          </div>
          <StatusBadge status={status} forStudent={forStudent} />
        </div>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      </Link>
    </li>
  );
}

export function RequestRows({ children }: { children: ReactNode }) {
  return <ul className="divide-y overflow-hidden rounded-lg border bg-card">{children}</ul>;
}

/** Mixed inquiries and transcript requests, as shown on the dashboards. */
export function SummaryList({
  requests,
  forStudent = false,
}: {
  requests: RequestSummary[];
  forStudent?: boolean;
}) {
  return (
    <RequestRows>
      {requests.map((request) => (
        <RequestRow
          key={request.id}
          href={requestPath(request.kind, request.id)}
          title={request.title}
          status={request.status}
          forStudent={forStudent}
          details={
            <>
              {KIND_LABELS[request.kind]}
              {!forStudent && ` · ${request.student_name}`} · Updated{" "}
              {formatDate(request.updated_at)}
            </>
          }
        />
      ))}
    </RequestRows>
  );
}
