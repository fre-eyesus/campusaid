"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { FormError } from "@/components/form-error";
import { API_PATH } from "@/components/requests/api";
import { SelectField, TextareaField } from "@/components/shared/fields";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import {
  REQUEST_STATUSES,
  type Page,
  type PersonRef,
  type RequestKind,
  type RequestStatus,
  type User,
} from "@/lib/types";

const message = (error: unknown) =>
  error ? (error instanceof ApiError ? error.message : "That didn't work. Try again.") : null;

const NOTE_HINTS: Partial<Record<RequestStatus, string>> = {
  rejected: "Required. Explain why, so the student knows what to do next.",
  waiting_for_student: "Required. Say what the student needs to send.",
};

export function StatusForm({
  kind,
  id,
  allowed,
  onChanged,
}: {
  kind: RequestKind;
  id: string;
  allowed: RequestStatus[];
  onChanged: () => void;
}) {
  const [status, setStatus] = useState<RequestStatus | "">("");
  const [note, setNote] = useState("");
  const [completionNotes, setCompletionNotes] = useState("");
  const canComplete =
    kind === "transcript" && (status === "ready_for_collection" || status === "completed");
  const required = status !== "" && status in NOTE_HINTS;

  const change = useMutation({
    mutationFn: () =>
      api.patch<unknown>(`${API_PATH[kind]}/${id}/status`, {
        status,
        note: note.trim() || null,
        ...(canComplete && completionNotes.trim() && { completion_notes: completionNotes }),
      }),
    onSuccess: () => {
      toast.success(`Status changed to ${REQUEST_STATUSES[status as RequestStatus]}.`);
      setStatus("");
      setNote("");
      setCompletionNotes("");
      onChanged();
    },
  });

  return (
    <form
      className="grid gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        change.mutate();
      }}
    >
      <FormError message={message(change.error)} />
      <SelectField
        label="Change status"
        value={status}
        onChange={(event) => {
          setStatus(event.target.value as RequestStatus | "");
          change.reset();
        }}
      >
        <option value="">Choose a status</option>
        {allowed.map((option) => (
          <option key={option} value={option}>
            {REQUEST_STATUSES[option]}
          </option>
        ))}
      </SelectField>
      {status && (
        <>
          <TextareaField
            label={required ? "Note to the student" : "Note to the student (optional)"}
            hint={NOTE_HINTS[status]}
            value={note}
            maxLength={5000}
            className="min-h-20"
            onChange={(event) => setNote(event.target.value)}
          />
          {canComplete && (
            <TextareaField
              label="Completion notes (optional)"
              hint="For example, where and when to collect it."
              value={completionNotes}
              maxLength={5000}
              className="min-h-20"
              onChange={(event) => setCompletionNotes(event.target.value)}
            />
          )}
          <Button type="submit" disabled={change.isPending || (required && !note.trim())}>
            {change.isPending ? "Saving…" : "Update status"}
          </Button>
        </>
      )}
    </form>
  );
}

export function AssignForm({
  kind,
  id,
  assigned,
  onChanged,
}: {
  kind: RequestKind;
  id: string;
  assigned: PersonRef | null;
  onChanged: () => void;
}) {
  const staff = useQuery({
    queryKey: ["assignable-staff"],
    queryFn: () => api.get<Page<User>>("/admin/users?role=staff&is_active=true&page_size=100"),
  });
  const assign = useMutation({
    mutationFn: (staffId: string) =>
      api.patch<unknown>(
        `/admin/${kind === "inquiry" ? "inquiries" : "transcript-requests"}/${id}/assign`,
        { staff_id: staffId || null },
      ),
    onSuccess: () => {
      toast.success("Assignment saved.");
      onChanged();
    },
  });
  const people = staff.data?.items ?? [];
  return (
    <div className="grid gap-3">
      <FormError message={message(assign.error ?? staff.error)} />
      <SelectField
        label="Assigned to"
        value={assign.isPending ? assign.variables : (assigned?.id ?? "")}
        disabled={staff.isPending || assign.isPending}
        onChange={(event) => assign.mutate(event.target.value)}
      >
        <option value="">Unassigned (department staff)</option>
        {assigned && !people.some((p) => p.id === assigned.id) && (
          <option value={assigned.id}>{assigned.full_name}</option>
        )}
        {people.map((person) => (
          <option key={person.id} value={person.id}>
            {person.full_name}
            {person.department && ` (${person.department.name})`}
          </option>
        ))}
      </SelectField>
    </div>
  );
}
