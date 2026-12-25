"use client";

import { RequireAuth } from "@/components/layout/require-auth";
import { InquiryForm } from "@/components/requests/inquiry-form";
import { PageHeader } from "@/components/shared/page-header";
import { useFresh } from "@/lib/use-fresh";

export default function NewInquiryFormPage() {
  const [formKey, startOver] = useFresh();
  return (
    <RequireAuth roles={["student"]}>
      {() => (
        <>
          <PageHeader
            title="New course inquiry"
            description="Department staff will review it and reply here."
            back={{ href: "/inquiries", label: "Course inquiries" }}
          />
          <InquiryForm key={formKey} onSubmitted={startOver} />
        </>
      )}
    </RequireAuth>
  );
}
