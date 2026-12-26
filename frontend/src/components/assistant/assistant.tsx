"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History, LoaderCircle, MessageSquareText, Plus, Send, Trash2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { FormError } from "@/components/form-error";
import { Answer, Question, sourcePlace } from "@/components/assistant/message";
import { ConfirmButton } from "@/components/shared/confirm-button";
import { ErrorState, LoadingRows } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type {
  AskResponse,
  ChatMessage,
  Citation,
  Conversation,
  ConversationDetail,
  Page,
} from "@/lib/types";
import { cn } from "@/lib/utils";

const MAX_QUESTION = 1000;
const LIST_KEY = ["conversations"] as const;
const chatKey = (id: string | null) => ["conversation", id] as const;

const EXAMPLES = [
  "How many credit hours can I register for?",
  "Until when can I drop a course?",
  "How do I appeal a grade?",
];

/** A question that failed is saved and may be asked again; show the repeat only once. */
export function withoutRepeats(messages: ChatMessage[]): ChatMessage[] {
  return messages.filter((message, index) => {
    const next = messages[index + 1];
    return !(message.role === "user" && next?.role === "user" && next.content === message.content);
  });
}

function ConversationList({
  activeId,
  onOpen,
}: {
  activeId: string | null;
  onOpen: (id: string | null) => void;
}) {
  const client = useQueryClient();
  const { data, error, isPending } = useQuery({
    queryKey: LIST_KEY,
    queryFn: () => api.get<Page<Conversation>>("/conversations?page_size=100"),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.delete<void>(`/conversations/${id}`),
    onSuccess: (_, id) => {
      if (id === activeId) onOpen(null);
      toast.success("Conversation deleted.");
      void client.invalidateQueries({ queryKey: LIST_KEY });
    },
    onError: () => toast.error("The conversation couldn't be deleted."),
  });

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <Button variant="outline" className="h-10 justify-start" onClick={() => onOpen(null)}>
        <Plus aria-hidden /> New conversation
      </Button>
      {isPending ? (
        <LoadingRows rows={3} />
      ) : error ? (
        <p className="text-sm text-muted-foreground">Your conversations couldn&apos;t be loaded.</p>
      ) : data.items.length === 0 ? (
        <p className="px-1 text-sm text-muted-foreground">
          Your conversations will be kept here. Only you can see them.
        </p>
      ) : (
        <ul aria-label="Conversations" className="-mx-1 grid gap-0.5 overflow-y-auto px-1">
          {data.items.map((conversation) => (
            <li
              key={conversation.id}
              className="group flex items-center rounded-md hover:bg-accent"
            >
              <button
                type="button"
                aria-current={conversation.id === activeId ? "true" : undefined}
                onClick={() => onOpen(conversation.id)}
                className={cn(
                  "min-w-0 flex-1 rounded-md px-3 py-2 text-left focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
                  conversation.id === activeId && "bg-accent",
                )}
              >
                <span className="block truncate text-sm font-medium">{conversation.title}</span>
                <span className="text-xs text-muted-foreground">
                  {formatDate(conversation.updated_at)}
                </span>
              </button>
              <ConfirmButton
                variant="ghost"
                size="icon"
                aria-label={`Delete "${conversation.title}"`}
                title="Delete this conversation?"
                description="The questions and answers will be removed permanently."
                confirmLabel="Delete"
                destructive
                onConfirm={() => remove.mutate(conversation.id)}
              >
                <Trash2 className="text-muted-foreground" aria-hidden />
              </ConfirmButton>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function SourcePanel({ citation, onClose }: { citation: Citation | null; onClose: () => void }) {
  return (
    <Sheet open={citation !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-lg">
        {citation && (
          <>
            <SheetHeader className="pr-12">
              <SheetTitle className="text-lg">{citation.document_title}</SheetTitle>
              <SheetDescription>
                {sourcePlace(citation) || "Passage used for this answer"}
              </SheetDescription>
            </SheetHeader>
            <div className="grid gap-4 px-4 pb-6">
              {!citation.is_current && (
                <p className="rounded-md border border-warning/50 bg-warning/10 p-3 text-sm">
                  This document has been replaced or withdrawn since the answer was given. Ask again
                  to get an answer from the current documents.
                </p>
              )}
              <blockquote className="border-l-4 border-primary/30 pl-4 leading-relaxed break-words whitespace-pre-wrap">
                {citation.excerpt}
              </blockquote>
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

export function Assistant() {
  const router = useRouter();
  const client = useQueryClient();
  const activeId = useSearchParams().get("c");
  const [draft, setDraft] = useState("");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [citation, setCitation] = useState<Citation | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  const chat = useQuery({
    queryKey: chatKey(activeId),
    queryFn: () => api.get<ConversationDetail>(`/conversations/${activeId}`),
    enabled: activeId !== null,
  });

  const ask = useMutation({
    mutationFn: async ({ question, id }: { question: string; id: string | null }) => {
      const conversationId = id ?? (await api.post<Conversation>("/conversations")).id;
      if (!id) {
        // Show the new conversation straight away, while the answer is being prepared.
        client.setQueryData<ConversationDetail>(chatKey(conversationId), {
          id: conversationId,
          title: question,
          created_at: "",
          updated_at: "",
          messages: [],
        });
        setAsking(conversationId);
        router.replace(`/assistant?c=${conversationId}`, { scroll: false });
      }
      try {
        const result = await api.post<AskResponse>(`/conversations/${conversationId}/messages`, {
          content: question,
        });
        // A refresh already under way could hold older messages; don't let it overwrite these.
        await client.cancelQueries({ queryKey: chatKey(conversationId) });
        const added = [result.question, result.answer];
        client.setQueryData<ConversationDetail>(
          chatKey(conversationId),
          (current) =>
            current && {
              ...current,
              ...result.conversation,
              messages: [
                ...current.messages.filter((m) => !added.some((a) => a.id === m.id)),
                ...added,
              ],
            },
        );
        return result;
      } finally {
        void client.invalidateQueries({ queryKey: LIST_KEY });
      }
    },
  });
  // The conversation the current (or last) question belongs to.
  const [asking, setAsking] = useState<string | null>(null);

  const mine = asking === activeId;
  const waiting = ask.isPending && mine;
  const failed = ask.isError && mine;
  const messages = withoutRepeats(chat.data?.messages ?? []);
  const showsPending =
    (waiting || failed) &&
    ask.variables &&
    // After a failure the saved question may already be in the loaded messages.
    !(messages.at(-1)?.role === "user" && messages.at(-1)?.content === ask.variables.question);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages.length, waiting, failed]);

  function send(question: string) {
    const text = question.trim();
    if (!text || ask.isPending) return;
    setAsking(activeId);
    setDraft("");
    ask.mutate({ question: text, id: activeId });
  }

  function open(id: string | null) {
    setHistoryOpen(false);
    router.push(id ? `/assistant?c=${id}` : "/assistant", { scroll: false });
    if (!id) input.current?.focus();
  }

  const empty = !activeId && !waiting && !failed;

  return (
    <div className="flex h-full min-h-0">
      <aside
        aria-label="Conversation history"
        className="hidden w-72 shrink-0 border-r bg-card p-4 xl:block"
      >
        <ConversationList activeId={activeId} onOpen={open} />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex h-14 shrink-0 items-center gap-2 border-b px-4 sm:px-6">
          <h1 className="min-w-0 flex-1 truncate text-lg font-semibold">
            {chat.data?.title || "AI assistant"}
          </h1>
          <Sheet open={historyOpen} onOpenChange={setHistoryOpen}>
            <SheetTrigger asChild>
              <Button variant="outline" className="xl:hidden">
                <History aria-hidden /> History
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="gap-0">
              <SheetHeader>
                <SheetTitle>Conversations</SheetTitle>
                <SheetDescription className="sr-only">
                  Open or delete a conversation
                </SheetDescription>
              </SheetHeader>
              <div className="min-h-0 flex-1 px-4 pb-4">
                <ConversationList activeId={activeId} onOpen={open} />
              </div>
            </SheetContent>
          </Sheet>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6">
            {empty && (
              <div className="grid justify-items-center gap-3 py-8 text-center sm:py-16">
                <MessageSquareText className="size-10 text-primary" aria-hidden />
                <h2 className="text-2xl font-semibold text-balance">What do you need to know?</h2>
                <p className="max-w-md text-muted-foreground">
                  Answers come only from official university documents, and always show their
                  source.
                </p>
                <ul className="mt-4 flex flex-wrap justify-center gap-2">
                  {EXAMPLES.map((example) => (
                    <li key={example}>
                      <Button
                        variant="outline"
                        className="h-auto py-2 whitespace-normal"
                        onClick={() => send(example)}
                      >
                        {example}
                      </Button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {chat.isLoading && <LoadingRows rows={2} />}
            {chat.error && !chat.data && <ErrorState error={chat.error} onRetry={chat.refetch} />}
            <div role="log" aria-label="Conversation" className="grid gap-5">
              {messages.map((message) =>
                message.role === "user" ? (
                  <Question key={message.id}>{message.content}</Question>
                ) : (
                  <Answer key={message.id} message={message} onCite={setCitation} />
                ),
              )}
              {showsPending && <Question>{ask.variables.question}</Question>}
              {waiting && (
                <p role="status" className="flex items-center gap-2 text-muted-foreground">
                  <LoaderCircle className="size-4 animate-spin" aria-hidden />
                  Searching the official documents…
                </p>
              )}
              {failed && ask.variables && (
                <div className="grid justify-items-start gap-3">
                  <FormError
                    message={
                      ask.error instanceof ApiError
                        ? ask.error.message
                        : "Something went wrong. Please try again."
                    }
                  />
                  <Button
                    variant="outline"
                    onClick={() => ask.mutate({ question: ask.variables.question, id: activeId })}
                  >
                    Try again
                  </Button>
                </div>
              )}
            </div>
            <div ref={end} />
          </div>
        </div>

        <form
          className="shrink-0 border-t bg-card px-4 py-3 sm:px-6"
          onSubmit={(event) => {
            event.preventDefault();
            send(draft);
          }}
        >
          <div className="mx-auto flex w-full max-w-3xl items-end gap-2">
            <Textarea
              ref={input}
              aria-label="Your question"
              placeholder="Ask a question"
              value={draft}
              maxLength={MAX_QUESTION}
              rows={1}
              className="max-h-40 min-h-11 resize-none py-2.5"
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  send(draft);
                }
              }}
            />
            <Button
              type="submit"
              size="icon"
              aria-label="Send question"
              className="size-11"
              disabled={!draft.trim() || ask.isPending}
            >
              <Send className="size-4.5" aria-hidden />
            </Button>
          </div>
          <p className="mx-auto mt-2 max-w-3xl text-xs text-muted-foreground">
            {draft.length > MAX_QUESTION * 0.8
              ? `${draft.length} of ${MAX_QUESTION} characters`
              : "Don't include personal details. Check the source before making a decision."}
          </p>
        </form>
      </div>
      <SourcePanel citation={citation} onClose={() => setCitation(null)} />
    </div>
  );
}
