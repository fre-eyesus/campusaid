"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { toast } from "sonner";

import { DocumentForm } from "@/components/admin/document-form";
import { RequireDocuments } from "@/components/admin/require-documents";
import { PageHeader } from "@/components/shared/page-header";
import { ErrorState, LoadingRows } from "@/components/shared/states";
import { api } from "@/lib/api";
import type { ManagedDocument } from "@/lib/types";
import { useFresh } from "@/lib/use-fresh";

export default function UploadDocumentPage() {
  return (
    <RequireDocuments>
      <Upload />
    </RequireDocuments>
  );
}

function Upload() {
  const router = useRouter();
  const [formKey, startOver] = useFresh();
  const replacesId = useSearchParams().get("replaces");
  const replaces = useQuery({
    queryKey: ["managed-document", replacesId],
    queryFn: () => api.get<ManagedDocument>(`/admin/documents/${replacesId}`),
    enabled: replacesId !== null,
  });
  return (
    <>
      <PageHeader
        title={replacesId ? "Upload a new version" : "Upload document"}
        description={
          replacesId
            ? "The current version stays in use until you approve this one."
            : "After it's processed, review the result and approve it."
        }
        back={{ href: "/documents/manage", label: "Manage documents" }}
      />
      {replaces.error ? (
        <ErrorState error={replaces.error} />
      ) : replacesId && !replaces.data ? (
        <LoadingRows />
      ) : (
        <div className="max-w-2xl">
          <DocumentForm
            key={`${replacesId}-${formKey}`}
            replaces={replaces.data}
            onCancel={() => router.push("/documents/manage")}
            onSaved={(saved) => {
              toast.success("Uploaded. Processing has started.");
              router.replace(`/documents/manage/${saved.id}`);
              startOver();
            }}
          />
        </div>
      )}
    </>
  );
}
