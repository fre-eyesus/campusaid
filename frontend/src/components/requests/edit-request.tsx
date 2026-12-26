"use client";

import { useQuery } from "@tanstack/react-query";

import {
  API_PATH,
  isInquiry,
  PAGE_PATH,
  requestKey,
  type AnyRequestDetail,
} from "@/components/requests/api";
import { InquiryForm } from "@/components/requests/inquiry-form";
import { TranscriptForm } from "@/components/requests/transcript-form";
import { PageHeader } from "@/components/shared/page-header";
import { ErrorState, LoadingRows } from "@/components/shared/states";
import { api } from "@/lib/api";
import type { RequestKind, User } from "@/lib/types";

export function EditRequest({ kind, id, user }: { kind: RequestKind; id: string; user: User }) {
  const { data, error, isPending, refetch } = useQuery({
    queryKey: requestKey(kind, id),
    queryFn: () => api.get<AnyRequestDetail>(`${API_PATH[kind]}/${id}`),
  });
  return (
    <>
      <PageHeader
        title={kind === "inquiry" ? "Edit inquiry" : "Edit transcript request"}
        description="You can make changes until staff start reviewing it."
        back={{ href: `${PAGE_PATH[kind]}/${id}`, label: "Back to the request" }}
      />
      {isPending ? (
        <LoadingRows />
      ) : error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : data.status !== "submitted" ? (
        <p>
          Staff are already reviewing this request, so it can&apos;t be edited. Add a reply instead.
        </p>
      ) : isInquiry(data) ? (
        <InquiryForm inquiry={data} />
      ) : (
        <TranscriptForm user={user} request={data} />
      )}
    </>
  );
}
