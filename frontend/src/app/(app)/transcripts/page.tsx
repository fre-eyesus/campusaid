"use client";

import { RequireAuth } from "@/components/layout/require-auth";
import { RequestList } from "@/components/requests/request-list";

export default function TranscriptListPage() {
  return <RequireAuth>{(user) => <RequestList kind="transcript" user={user} />}</RequireAuth>;
}
