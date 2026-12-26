"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormError } from "@/components/form-error";
import { FormField } from "@/components/form-field";
import { FileField, SelectField, TextareaField } from "@/components/shared/fields";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { applyServerErrors } from "@/lib/form-errors";
import { newIdempotencyKey } from "@/lib/format";
import { INQUIRY_CATEGORIES, type Inquiry } from "@/lib/types";
import { inquirySchema, type InquiryValues } from "@/lib/validation";

const MAX_MB = 5;

export function InquiryForm({
  inquiry,
  onSubmitted,
}: {
  inquiry?: Inquiry;
  onSubmitted?: () => void;
}) {
  const router = useRouter();
  const client = useQueryClient();
  // One key per form: pressing Submit twice, or retrying, can't create two inquiries.
  const [idempotencyKey] = useState(newIdempotencyKey);
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string>();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<InquiryValues>({
    resolver: zodResolver(inquirySchema),
    defaultValues: {
      title: inquiry?.title ?? "",
      category: inquiry?.category ?? "",
      description: inquiry?.description ?? "",
    },
  });

  function chooseFile(chosen: File | null) {
    const problem = !chosen
      ? undefined
      : !/\.(pdf|png|jpe?g)$/i.test(chosen.name)
        ? "Attach a PDF, PNG, or JPG file."
        : chosen.size > MAX_MB * 1024 * 1024
          ? `The file is larger than ${MAX_MB} MB.`
          : undefined;
    setFileError(problem);
    setFile(chosen);
  }

  const onSubmit = handleSubmit(async (values) => {
    if (fileError) return;
    setFormError(null);
    try {
      let saved: Inquiry;
      if (inquiry) {
        saved = await api.patch<Inquiry>(`/inquiries/${inquiry.id}`, values);
      } else {
        const form = new FormData();
        for (const [name, value] of Object.entries(values)) form.set(name, value);
        if (file) form.set("attachment", file);
        saved = await api.post<Inquiry>("/inquiries", form, {
          headers: { "Idempotency-Key": idempotencyKey },
        });
      }
      await client.invalidateQueries();
      toast.success(inquiry ? "Changes saved." : "Inquiry submitted.");
      router.replace(`/inquiries/${saved.id}`);
      onSubmitted?.();
    } catch (error) {
      setFormError(applyServerErrors(error, setError, ["title", "category", "description"]));
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="grid max-w-2xl gap-5">
      <FormError message={formError} />
      <FormField
        label="Title"
        placeholder="For example: Prerequisite for Algorithms"
        maxLength={160}
        error={errors.title?.message}
        {...register("title")}
      />
      <SelectField label="Category" error={errors.category?.message} {...register("category")}>
        <option value="">Choose a category</option>
        {Object.entries(INQUIRY_CATEGORIES).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </SelectField>
      <TextareaField
        label="Description"
        hint="Include the course names and anything staff need to know."
        maxLength={5000}
        error={errors.description?.message}
        {...register("description")}
      />
      {!inquiry && (
        <FileField
          label="Supporting file (optional)"
          accept=".pdf,.png,.jpg,.jpeg"
          hint={`PDF, PNG, or JPG, up to ${MAX_MB} MB.`}
          error={fileError}
          onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
        />
      )}
      <div className="flex gap-2">
        <Button type="submit" size="lg" disabled={isSubmitting}>
          {isSubmitting ? "Saving…" : inquiry ? "Save changes" : "Submit inquiry"}
        </Button>
        <Button asChild variant="ghost" size="lg">
          <Link href={inquiry ? `/inquiries/${inquiry.id}` : "/inquiries"}>Cancel</Link>
        </Button>
      </div>
    </form>
  );
}
