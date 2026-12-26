"use client";

import { useQuery } from "@tanstack/react-query";
import { ClipboardList, FileText, Library, MessageSquareText } from "lucide-react";
import Link from "next/link";

import { Section, Shortcut } from "@/components/dashboard/parts";
import { SummaryList } from "@/components/requests/request-row";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { api } from "@/lib/api";
import { plural } from "@/lib/format";
import type { StudentDashboard as Data, User } from "@/lib/types";

export function StudentDashboard({ user }: { user: User }) {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["dashboard", "student"],
    queryFn: () => api.get<Data>("/student/dashboard"),
  });
  return (
    <>
      <PageHeader
        title={`Welcome, ${user.full_name.split(" ")[0]}`}
        description={
          data &&
          (data.open_requests === 0
            ? "You have no open requests."
            : `You have ${plural(data.open_requests, "open request")}.`)
        }
      />
      {data && data.waiting_for_you > 0 && (
        <p className="mb-6 rounded-lg border border-warning/50 bg-warning/10 p-4">
          <strong className="font-medium">
            {data.waiting_for_you === 1
              ? "One of your requests needs a reply from you."
              : `${data.waiting_for_you} of your requests need a reply from you.`}
          </strong>{" "}
          Look for “Waiting for you” in the list below.
        </p>
      )}
      {!user.department && (
        <p className="mb-6 rounded-lg border bg-card p-4">
          <Link href="/profile" className="font-medium text-primary underline underline-offset-4">
            Choose your department
          </Link>{" "}
          so your requests go to the right staff.
        </p>
      )}
      <ul className="grid gap-3 sm:grid-cols-2">
        <Shortcut href="/assistant" icon={MessageSquareText} title="Ask the AI assistant">
          Get answers from official documents, with their sources.
        </Shortcut>
        <Shortcut href="/inquiries/new" icon={ClipboardList} title="Submit a course inquiry">
          Ask department staff about course registration.
        </Shortcut>
        <Shortcut href="/transcripts/new" icon={FileText} title="Request a transcript">
          Official or unofficial, tracked until it&apos;s ready.
        </Shortcut>
        <Shortcut href="/documents" icon={Library} title="Browse official documents">
          See which regulations and guides are in force.
        </Shortcut>
      </ul>
      <Section
        title="Recent requests"
        action={
          data?.unread_notifications
            ? {
                href: "/notifications",
                label: plural(data.unread_notifications, "unread notification"),
              }
            : undefined
        }
      >
        {isPending ? (
          <LoadingRows rows={3} />
        ) : error ? (
          <ErrorState error={error} onRetry={refetch} />
        ) : data.recent_requests.length === 0 ? (
          <EmptyState icon={ClipboardList} title="No requests yet">
            Inquiries and transcript requests you submit will appear here.
          </EmptyState>
        ) : (
          <SummaryList requests={data.recent_requests} forStudent />
        )}
      </Section>
    </>
  );
}
