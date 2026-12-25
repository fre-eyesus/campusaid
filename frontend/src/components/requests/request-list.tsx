"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ClipboardList, Plus } from "lucide-react";
import Link from "next/link";

import {
  API_PATH,
  PAGE_PATH,
  requestSubtitle,
  requestTitle,
  type AnyRequest,
} from "@/components/requests/api";
import { RequestRow, RequestRows } from "@/components/requests/request-row";
import { FilterSelect, SearchBox } from "@/components/shared/fields";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { EmptyState, ErrorState, LoadingRows } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { formatDate, toQuery } from "@/lib/format";
import {
  INQUIRY_CATEGORIES,
  REQUEST_STATUSES,
  STATUSES_BY_KIND,
  type Page,
  type RequestKind,
  type User,
} from "@/lib/types";
import { useFilters } from "@/lib/use-filters";

const TEXT = {
  inquiry: {
    title: "Course inquiries",
    student: "Questions about course registration, answered by department staff.",
    staff: "Course-registration questions from students.",
    action: "New inquiry",
    empty: "No inquiries yet",
    emptyHelp: "Ask about eligibility, prerequisites, credit hours, withdrawal, and more.",
  },
  transcript: {
    title: "Transcript requests",
    student: "Request a transcript and follow it until it's ready.",
    staff: "Requests for official and unofficial transcripts.",
    action: "New request",
    empty: "No transcript requests yet",
    emptyHelp: "Submit a request and we'll tell you as it moves along.",
  },
} as const;

export function RequestList({ kind, user }: { kind: RequestKind; user: User }) {
  const text = TEXT[kind];
  const forStudent = user.role === "student";
  const filters = useFilters();
  const [status, q, assigned, category] = ["status", "q", "assigned", "category"].map(filters.get);
  const filtered = Boolean(status || q || assigned || category);
  const query = toQuery({
    page: filters.page,
    status,
    ...(forStudent ? {} : { q, assigned, category: kind === "inquiry" ? category : "" }),
  });
  const { data, error, isPending, refetch } = useQuery({
    queryKey: ["requests", kind, query],
    queryFn: () => api.get<Page<AnyRequest>>(`${API_PATH[kind]}${forStudent ? "/my" : ""}${query}`),
    placeholderData: keepPreviousData,
  });

  const create = (
    <Button asChild>
      <Link href={`${PAGE_PATH[kind]}/new`}>
        <Plus aria-hidden /> {text.action}
      </Link>
    </Button>
  );
  const statuses = Object.fromEntries(
    STATUSES_BY_KIND[kind].map((s) => [
      s,
      forStudent && s === "waiting_for_student" ? "Waiting for you" : REQUEST_STATUSES[s],
    ]),
  );

  return (
    <>
      <PageHeader
        title={text.title}
        description={forStudent ? text.student : text.staff}
        actions={forStudent && create}
      />
      <div className="mb-4 flex flex-wrap gap-2">
        {!forStudent && (
          <SearchBox
            label={kind === "inquiry" ? "Search title, name, or student ID" : "Search name or ID"}
            value={q}
            onChange={(value) => filters.set({ q: value })}
          />
        )}
        <FilterSelect
          label="Status"
          all="All statuses"
          value={status}
          options={statuses}
          onChange={(value) => filters.set({ status: value })}
        />
        {!forStudent && kind === "inquiry" && (
          <FilterSelect
            label="Category"
            all="All categories"
            value={category}
            options={INQUIRY_CATEGORIES}
            onChange={(value) => filters.set({ category: value })}
          />
        )}
        {!forStudent && (
          <FilterSelect
            label="Assignment"
            all="Any assignment"
            value={assigned}
            options={
              user.role === "staff"
                ? { me: "Assigned to me", none: "Unassigned" }
                : { none: "Unassigned" }
            }
            onChange={(value) => filters.set({ assigned: value })}
          />
        )}
      </div>

      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : data.items.length === 0 ? (
        filtered ? (
          <EmptyState
            icon={ClipboardList}
            title="Nothing matches these filters"
            action={
              <Button
                variant="outline"
                onClick={() => filters.set({ status: "", q: "", assigned: "", category: "" })}
              >
                Clear filters
              </Button>
            }
          />
        ) : (
          <EmptyState icon={ClipboardList} title={text.empty} action={forStudent && create}>
            {forStudent ? text.emptyHelp : "New requests from your students will appear here."}
          </EmptyState>
        )
      ) : (
        <>
          <RequestRows>
            {data.items.map((request) => (
              <RequestRow
                key={request.id}
                href={`${PAGE_PATH[kind]}/${request.id}`}
                title={requestTitle(request)}
                status={request.status}
                forStudent={forStudent}
                details={
                  <>
                    {request.student && (
                      <>
                        {request.student.full_name} ({request.student.student_id}) ·{" "}
                      </>
                    )}
                    {requestSubtitle(request)} · {formatDate(request.created_at)}
                    {!forStudent &&
                      ` · ${request.assigned_staff ? request.assigned_staff.full_name : "Unassigned"}`}
                  </>
                }
              />
            ))}
          </RequestRows>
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
