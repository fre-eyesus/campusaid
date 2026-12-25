"use client";

import { useQuery } from "@tanstack/react-query";
import { CircleCheck } from "lucide-react";
import Link from "next/link";

import { Section } from "@/components/dashboard/parts";
import { SummaryList } from "@/components/requests/request-row";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { api } from "@/lib/api";
import type { StaffDashboard as Data, User } from "@/lib/types";

// The most the dashboard endpoint returns.
const SHOWN = 6;
const LINK = "font-medium text-primary underline underline-offset-4";

export function StaffDashboard({ user }: { user: User }) {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["dashboard", "staff"],
    queryFn: () => api.get<Data>("/staff/dashboard"),
  });
  return (
    <>
      <PageHeader
        title={`Welcome, ${user.full_name.split(" ")[0]}`}
        description={user.department?.name}
      />
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : (
        <>
          <dl className="grid gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-3">
            {[
              ["Assigned to you", data.assigned_to_you],
              ["Unassigned in your department", data.unassigned],
              ["Waiting for the student", data.waiting_for_student],
            ].map(([label, value]) => (
              <div key={label} className="flex flex-col-reverse bg-card p-4">
                <dt className="mt-1 text-sm font-medium">{label}</dt>
                <dd className="text-3xl font-semibold tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
          <Section title="Needs your attention">
            {data.to_do.length === 0 ? (
              <EmptyState icon={CircleCheck} title="You're all caught up">
                New requests and student replies will appear here, oldest first.
              </EmptyState>
            ) : (
              <>
                <SummaryList requests={data.to_do} />
                {data.to_do.length >= SHOWN && (
                  <p className="mt-3 text-sm text-muted-foreground">
                    These are the {SHOWN} oldest. See all{" "}
                    <Link href="/inquiries" className={LINK}>
                      course inquiries
                    </Link>{" "}
                    and{" "}
                    <Link href="/transcripts" className={LINK}>
                      transcript requests
                    </Link>
                    .
                  </p>
                )}
              </>
            )}
          </Section>
        </>
      )}
    </>
  );
}
