"use client";

import { useParams } from "next/navigation";

import { RequireAuth } from "@/components/layout/require-auth";
import { RequestDetail } from "@/components/requests/request-detail";

export default function InquiryDetailPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <RequireAuth>{(user) => <RequestDetail kind="inquiry" id={id} user={user} />}</RequireAuth>
  );
}
