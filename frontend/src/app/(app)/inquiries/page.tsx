"use client";

import { RequireAuth } from "@/components/layout/require-auth";
import { RequestList } from "@/components/requests/request-list";

export default function InquiryListPage() {
  return <RequireAuth>{(user) => <RequestList kind="inquiry" user={user} />}</RequireAuth>;
}
