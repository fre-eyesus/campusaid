"use client";

import { RequireAuth } from "@/components/layout/require-auth";
import { TranscriptForm } from "@/components/requests/transcript-form";
import { PageHeader } from "@/components/shared/page-header";
import { useFresh } from "@/lib/use-fresh";

export default function NewTranscriptFormPage() {
  const [formKey, startOver] = useFresh();
  return (
    <RequireAuth roles={["student"]}>
      {(user) => (
        <>
          <PageHeader
            title="New transcript request"
            description="You'll be notified at every step until it's ready."
            back={{ href: "/transcripts", label: "Transcript requests" }}
          />
          <TranscriptForm key={formKey} user={user} onSubmitted={startOver} />
        </>
      )}
    </RequireAuth>
  );
}
