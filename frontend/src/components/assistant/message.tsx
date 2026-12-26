"use client";

import { BookOpen, CircleHelp, TriangleAlert } from "lucide-react";

import { AnswerText } from "@/components/assistant/answer-text";
import type { ChatMessage, Citation } from "@/lib/types";

export function sourcePlace(citation: Citation): string {
  return [citation.section_title, citation.page_number && `page ${citation.page_number}`]
    .filter(Boolean)
    .join(", ");
}

export function Question({ children }: { children: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-4 py-2.5 break-words whitespace-pre-wrap text-primary-foreground">
        <span className="sr-only">You asked: </span>
        {children}
      </p>
    </div>
  );
}

export function Answer({
  message,
  onCite,
}: {
  message: ChatMessage;
  onCite: (citation: Citation) => void;
}) {
  if (message.is_refusal) {
    return (
      <div className="flex max-w-[95%] gap-3 rounded-lg border border-dashed bg-muted/50 p-4">
        <CircleHelp className="mt-0.5 size-5 shrink-0 text-muted-foreground" aria-hidden />
        <div>
          <p className="font-medium">No verified answer</p>
          <p className="mt-1">{message.content}</p>
        </div>
      </div>
    );
  }
  // Readers see 1, 2, 3 whatever the internal labels are.
  const labels = new Map(message.citations.map((c, index) => [c.label, index + 1]));
  return (
    <div className="max-w-[95%] rounded-lg border bg-card">
      <div className="p-4">
        <span className="sr-only">Answer: </span>
        {message.conflict && (
          <div className="mb-3 flex gap-2.5 rounded-md border border-warning/50 bg-warning/10 p-3 text-sm">
            <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
            <p>
              <strong>The official documents disagree.</strong> Confirm with the responsible
              department before relying on this.
            </p>
          </div>
        )}
        <AnswerText
          text={message.content}
          labels={labels}
          onCite={(label) => {
            const citation = message.citations.find((c) => c.label === label);
            if (citation) onCite(citation);
          }}
        />
      </div>
      {message.citations.length > 0 && (
        <div className="border-t bg-muted/40 px-4 py-3">
          <p className="mb-1.5 flex items-center gap-1.5 text-sm font-medium">
            <BookOpen className="size-4" aria-hidden /> Sources
          </p>
          <ol className="grid gap-0.5">
            {message.citations.map((citation, index) => (
              <li key={citation.label}>
                <button
                  type="button"
                  onClick={() => onCite(citation)}
                  className="flex w-full gap-2 rounded-md px-1.5 py-1 text-left text-sm hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
                >
                  <span className="font-semibold text-primary">{index + 1}</span>
                  <span className="min-w-0 break-words">
                    <span className="font-medium underline decoration-border underline-offset-4">
                      {citation.document_title}
                    </span>
                    {sourcePlace(citation) && (
                      <span className="text-muted-foreground"> · {sourcePlace(citation)}</span>
                    )}
                    {!citation.is_current && (
                      <span className="font-medium"> (no longer in force)</span>
                    )}
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
