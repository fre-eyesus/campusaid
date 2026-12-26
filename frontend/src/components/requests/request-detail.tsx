"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Lock, Pencil } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { toast } from "sonner";

import {
  API_PATH,
  isInquiry,
  PAGE_PATH,
  requestKey,
  requestTitle,
  type AnyRequestDetail,
} from "@/components/requests/api";
import { ReplyForm } from "@/components/requests/reply-form";
import { AssignForm, StatusForm } from "@/components/requests/staff-actions";
import { PageHeader } from "@/components/shared/page-header";
import { ErrorState, LoadingRows } from "@/components/shared/states";
import { StatusBadge } from "@/components/shared/status-badge";
import { Button } from "@/components/ui/button";
import { api, ApiError, downloadFile } from "@/lib/api";
import { formatBytes, formatDateTime } from "@/lib/format";
import {
  CLOSED_STATUSES,
  INQUIRY_CATEGORIES,
  REQUEST_STATUSES,
  type RequestKind,
  type RequestReply,
  type StatusChange,
  type User,
} from "@/lib/types";
import { cn } from "@/lib/utils";

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={cn("min-w-0", wide && "sm:col-span-2")}>
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="break-words whitespace-pre-wrap">{children}</dd>
    </div>
  );
}

function Reply({ reply, viewer }: { reply: RequestReply; viewer: User }) {
  const own = reply.author.id === viewer.id;
  return (
    <li
      className={cn(
        "rounded-lg border bg-card p-4",
        reply.is_internal && "border-warning/50 bg-warning/5",
      )}
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
        <span className="font-medium">{own ? "You" : reply.author.full_name}</span>
        {!own && reply.author.role !== "student" && (
          <span className="text-muted-foreground">
            {reply.author.role === "admin" ? "Administrator" : "Staff"}
          </span>
        )}
        {reply.is_internal && (
          <span className="inline-flex items-center gap-1 font-medium">
            <Lock className="size-3.5" aria-hidden /> Internal note
          </span>
        )}
        <time dateTime={reply.created_at} className="ml-auto text-muted-foreground">
          {formatDateTime(reply.created_at)}
        </time>
      </div>
      <p className="mt-2 break-words whitespace-pre-wrap">{reply.message}</p>
      {reply.documents.length > 0 && (
        <ul className="mt-3 grid gap-1 border-t pt-3 text-sm">
          {reply.documents.map((document, index) => (
            <li key={document.document_id ?? index} className="flex items-center gap-2">
              <FileText className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              <span className="break-words">{document.title}</span>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

function History({ history, forStudent }: { history: StatusChange[]; forStudent: boolean }) {
  return (
    <ol className="grid gap-0">
      {history.map((change, index) => (
        <li key={change.created_at + change.new_status} className="relative pb-5 pl-6 last:pb-0">
          {index < history.length - 1 && (
            <span aria-hidden className="absolute top-3 bottom-0 left-[0.28rem] w-px bg-border" />
          )}
          <span
            aria-hidden
            className={cn(
              "absolute top-1.5 left-0 size-2.5 rounded-full border-2 border-primary",
              index === history.length - 1 ? "bg-primary" : "bg-card",
            )}
          />
          <p className="text-sm font-medium">
            {forStudent && change.new_status === "waiting_for_student"
              ? "Waiting for you"
              : REQUEST_STATUSES[change.new_status]}
          </p>
          <p className="text-xs text-muted-foreground">
            <time dateTime={change.created_at}>{formatDateTime(change.created_at)}</time> ·{" "}
            {change.actor.full_name}
          </p>
          {change.note && (
            <p className="mt-1.5 text-sm break-words whitespace-pre-wrap">{change.note}</p>
          )}
        </li>
      ))}
    </ol>
  );
}

function Facts({ request, kind }: { request: AnyRequestDetail; kind: RequestKind }) {
  async function download(filename: string) {
    try {
      await downloadFile(`${API_PATH[kind]}/${request.id}/attachment`, filename);
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "The download failed.");
    }
  }
  return (
    <dl className="grid gap-4 rounded-lg border bg-card p-4 sm:grid-cols-2">
      {request.student && (
        <>
          <Fact label="Student">
            {request.student.full_name} ({request.student.student_id})
          </Fact>
          <Fact label="Email">{request.student.email}</Fact>
        </>
      )}
      {isInquiry(request) ? (
        <>
          <Fact label="Category">{INQUIRY_CATEGORIES[request.category]}</Fact>
          {request.attachment_filename && (
            <Fact label="Attachment">
              <Button
                variant="link"
                className="h-auto max-w-full p-0"
                onClick={() => download(request.attachment_filename!)}
              >
                <Download aria-hidden />
                <span className="truncate">{request.attachment_filename}</span>
                <span className="font-normal text-muted-foreground">
                  ({formatBytes(request.attachment_size_bytes ?? 0)})
                </span>
              </Button>
            </Fact>
          )}
          <Fact label="Description" wide>
            {request.description}
          </Fact>
        </>
      ) : (
        <>
          {!request.student && (
            <Fact label="Name and student ID">
              {request.full_name} ({request.student_number})
            </Fact>
          )}
          <Fact label="Department">{request.department_name}</Fact>
          <Fact label="Programme">
            {request.program}, year {request.year_of_study}
          </Fact>
          <Fact label="Purpose" wide>
            {request.purpose}
          </Fact>
          {request.additional_information && (
            <Fact label="Additional information" wide>
              {request.additional_information}
            </Fact>
          )}
        </>
      )}
    </dl>
  );
}

export function RequestDetail({ kind, id, user }: { kind: RequestKind; id: string; user: User }) {
  const client = useQueryClient();
  const forStudent = user.role === "student";
  const {
    data: request,
    error,
    isPending,
    refetch,
  } = useQuery({
    queryKey: requestKey(kind, id),
    queryFn: () => api.get<AnyRequestDetail>(`${API_PATH[kind]}/${id}`),
  });
  const back = {
    href: PAGE_PATH[kind],
    label: kind === "inquiry" ? "Course inquiries" : "Transcript requests",
  };
  if (isPending) return <LoadingRows />;
  if (error) {
    return (
      <>
        <PageHeader
          title={kind === "inquiry" ? "Course inquiry" : "Transcript request"}
          back={back}
        />
        <ErrorState error={error} onRetry={refetch} />
      </>
    );
  }

  // Lists, dashboards, and notifications all change with a request.
  const refresh = () => void client.invalidateQueries();
  const closed = CLOSED_STATUSES.includes(request.status);
  const waiting = request.status === "waiting_for_student";
  const lastNote = request.history.at(-1)?.note;
  const completionNotes = isInquiry(request) ? null : request.completion_notes;

  return (
    <>
      <PageHeader
        back={back}
        title={requestTitle(request)}
        description={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
            <StatusBadge status={request.status} forStudent={forStudent} />
            Submitted {formatDateTime(request.created_at)}
          </span>
        }
        actions={
          forStudent &&
          request.status === "submitted" && (
            <Button asChild variant="outline">
              <Link href={`${PAGE_PATH[kind]}/${id}/edit`}>
                <Pencil aria-hidden /> Edit
              </Link>
            </Button>
          )
        }
      />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <div className="grid min-w-0 gap-6">
          {forStudent && waiting && (
            <div className="rounded-lg border border-warning/50 bg-warning/10 p-4">
              <p className="font-medium">Staff need something from you</p>
              {lastNote && <p className="mt-1 break-words whitespace-pre-wrap">{lastNote}</p>}
              <p className="mt-2 text-sm">Reply below to send the request back for review.</p>
            </div>
          )}
          {completionNotes && (
            <div className="rounded-lg border border-success/40 bg-success/10 p-4">
              <p className="font-medium">Completion notes</p>
              <p className="mt-1 break-words whitespace-pre-wrap">{completionNotes}</p>
            </div>
          )}
          <Facts request={request} kind={kind} />
          <section aria-labelledby="replies" className="grid gap-3">
            <h2 id="replies" className="text-lg font-semibold">
              Replies
            </h2>
            {request.responses.length > 0 ? (
              <ul className="grid gap-3">
                {request.responses.map((reply) => (
                  <Reply key={reply.id} reply={reply} viewer={user} />
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">No replies yet.</p>
            )}
            {closed && (
              <p className="text-sm text-muted-foreground">
                This request is closed.{" "}
                {forStudent ? "Submit a new one if you still need help." : ""}
              </p>
            )}
            {(!closed || !forStudent) && (
              <ReplyForm
                kind={kind}
                id={id}
                staff={!forStudent}
                closed={closed}
                needsReply={forStudent && waiting}
                onSent={refresh}
              />
            )}
          </section>
        </div>
        <aside aria-label="Status and actions" className="grid gap-6 lg:sticky lg:top-24">
          {!forStudent && !closed && (
            <section
              aria-label="Handle request"
              className="grid gap-5 rounded-lg border bg-card p-4"
            >
              <StatusForm
                key={request.status}
                kind={kind}
                id={id}
                allowed={request.allowed_statuses ?? []}
                onChanged={refresh}
              />
              {user.role === "admin" ? (
                <AssignForm
                  kind={kind}
                  id={id}
                  assigned={request.assigned_staff ?? null}
                  onChanged={refresh}
                />
              ) : (
                <p className="text-sm">
                  <span className="text-muted-foreground">Assigned to: </span>
                  {request.assigned_staff
                    ? request.assigned_staff.id === user.id
                      ? "You"
                      : request.assigned_staff.full_name
                    : "Any staff in the department"}
                </p>
              )}
            </section>
          )}
          <section aria-labelledby="history" className="rounded-lg border bg-card p-4">
            <h2 id="history" className="mb-4 text-lg font-semibold">
              Status history
            </h2>
            <History history={request.history} forStudent={forStudent} />
          </section>
        </aside>
      </div>
    </>
  );
}
