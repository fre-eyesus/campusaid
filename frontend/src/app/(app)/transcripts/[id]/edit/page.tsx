"use client";

import { useParams } from "next/navigation";

import { RequireAuth } from "@/components/layout/require-auth";
import { EditRequest } from "@/components/requests/edit-request";

export default function EditTranscriptPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <RequireAuth roles={["student"]}>
      {(user) => <EditRequest kind="transcript" id={id} user={user} />}
    </RequireAuth>
  );
}
