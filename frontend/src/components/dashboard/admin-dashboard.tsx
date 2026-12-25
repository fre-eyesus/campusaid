"use client";

import { useQuery } from "@tanstack/react-query";
import { ClipboardList } from "lucide-react";
import Link from "next/link";

import { Section, Stats } from "@/components/dashboard/parts";
import { SummaryList } from "@/components/requests/request-row";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { api } from "@/lib/api";
import { plural } from "@/lib/format";
import type { AdminDashboard as Data } from "@/lib/types";

export function AdminDashboard() {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["dashboard", "admin"],
    queryFn: () => api.get<Data>("/admin/dashboard"),
  });
  const alerts = data
    ? [
        data.failed_documents > 0 && {
          href: "/documents/manage?processing_status=failed",
          text: `${plural(data.failed_documents, "document")} couldn't be processed`,
        },
        data.documents_to_review > 0 && {
          href: "/documents/manage?approval_status=pending",
          text: `${plural(data.documents_to_review, "document")} ready for approval`,
        },
      ].filter((alert) => alert !== false)
    : [];
  return (
    <>
      <PageHeader title="Overview" />
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : (
        <>
          {alerts.length > 0 && (
            <ul className="mb-6 grid gap-1 rounded-lg border border-warning/50 bg-warning/10 p-4">
              {alerts.map((alert) => (
                <li key={alert.href}>
                  <Link href={alert.href} className="font-medium underline underline-offset-4">
                    {alert.text}
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <Stats
            stats={[
              {
                label: "Open requests",
                value: data.pending_requests,
                note: `${data.unassigned_requests} unassigned`,
              },
              { label: "Course inquiries", value: data.inquiries, href: "/inquiries" },
              {
                label: "Transcript requests",
                value: data.transcript_requests,
                href: "/transcripts",
              },
              {
                label: "Documents in force",
                value: data.active_documents,
                href: "/documents/manage",
                note: `${data.documents} uploaded`,
              },
              { label: "Students", value: data.students, href: "/admin/users?role=student" },
              { label: "Staff", value: data.staff, href: "/admin/users?role=staff" },
            ]}
          />
          <Section title="Recently updated requests">
            {data.recent_requests.length === 0 ? (
              <EmptyState icon={ClipboardList} title="No requests yet" />
            ) : (
              <SummaryList requests={data.recent_requests} />
            )}
          </Section>
        </>
      )}
    </>
  );
}
