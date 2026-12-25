"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { FileText, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { FormError } from "@/components/form-error";
import { API_PATH } from "@/components/requests/api";
import { SelectField, TextareaField } from "@/components/shared/fields";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import type { LibraryDocument, Page, RequestKind, RequestReply } from "@/lib/types";

export function ReplyForm({
  kind,
  id,
  staff,
  closed,
  needsReply,
  onSent,
}: {
  kind: RequestKind;
  id: string;
  staff: boolean;
  closed: boolean;
  /** Staff asked the student for something. */
  needsReply: boolean;
  onSent: () => void;
}) {
  const [message, setMessage] = useState("");
  const [internalChoice, setInternal] = useState(false);
  const [linked, setLinked] = useState<LibraryDocument[]>([]);
  // Closed requests accept internal notes only.
  const internal = staff && (internalChoice || closed);

  const library = useQuery({
    queryKey: ["library", "all"],
    queryFn: () => api.get<Page<LibraryDocument>>("/documents?page_size=100"),
    enabled: staff,
  });
  const send = useMutation({
    mutationFn: () =>
      api.post<RequestReply>(`${API_PATH[kind]}/${id}/responses`, {
        message,
        ...(staff && {
          is_internal: internal,
          document_ids: internal ? [] : linked.map((document) => document.id),
        }),
      }),
    onSuccess: () => {
      setMessage("");
      setLinked([]);
      toast.success(internal ? "Internal note added." : "Reply sent.");
      onSent();
    },
  });

  const available = library.data?.items.filter((d) => !linked.some((l) => l.id === d.id)) ?? [];

  return (
    <form
      className="grid gap-4 rounded-lg border bg-card p-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (message.trim()) send.mutate();
      }}
    >
      <FormError
        message={
          send.error &&
          (send.error instanceof ApiError ? send.error.message : "Your reply couldn't be sent.")
        }
      />
      <TextareaField
        label={internal ? "Internal note" : needsReply ? "Send the requested information" : "Reply"}
        hint={
          internal
            ? "Only staff and administrators can see this."
            : staff
              ? "The student will see this and be notified."
              : undefined
        }
        value={message}
        maxLength={5000}
        onChange={(event) => setMessage(event.target.value)}
        className={internal ? "border-warning/50 bg-warning/5" : undefined}
      />
      {staff && !internal && (
        <div className="grid gap-2">
          {linked.length > 0 && (
            <ul className="flex flex-wrap gap-2">
              {linked.map((document) => (
                <li
                  key={document.id}
                  className="inline-flex max-w-full items-center gap-1.5 rounded-md border bg-muted/60 py-1 pr-1 pl-2.5 text-sm"
                >
                  <FileText className="size-3.5 shrink-0" aria-hidden />
                  <span className="truncate">{document.title}</span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-xs"
                    aria-label={`Remove ${document.title}`}
                    onClick={() => setLinked(linked.filter((d) => d.id !== document.id))}
                  >
                    <X aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
          )}
          {linked.length < 5 && available.length > 0 && (
            <SelectField
              label="Link an official document (optional)"
              value=""
              onChange={(event) => {
                const document = available.find((d) => d.id === event.target.value);
                if (document) setLinked([...linked, document]);
              }}
            >
              <option value="">Choose a document</option>
              {available.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.title}
                </option>
              ))}
            </SelectField>
          )}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {staff && !closed ? (
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={internalChoice}
              onChange={(event) => setInternal(event.target.checked)}
              className="size-4 accent-primary"
            />
            Internal note, hidden from the student
          </label>
        ) : (
          <span />
        )}
        <Button type="submit" disabled={send.isPending || !message.trim()}>
          {send.isPending ? "Sending…" : internal ? "Add note" : "Send reply"}
        </Button>
      </div>
    </form>
  );
}
