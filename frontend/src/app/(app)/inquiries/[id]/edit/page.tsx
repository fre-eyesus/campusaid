"use client";

import { useParams } from "next/navigation";

import { RequireAuth } from "@/components/layout/require-auth";
import { EditRequest } from "@/components/requests/edit-request";

export default function EditInquiryPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <RequireAuth roles={["student"]}>
      {(user) => <EditRequest kind="inquiry" id={id} user={user} />}
    </RequireAuth>
  );
}
