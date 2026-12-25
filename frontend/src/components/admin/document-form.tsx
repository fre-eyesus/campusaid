"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormError } from "@/components/form-error";
import { FormField } from "@/components/form-field";
import { FileField, SelectField, TextareaField } from "@/components/shared/fields";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { applyServerErrors } from "@/lib/form-errors";
import { DOCUMENT_CATEGORIES, type ManagedDocument } from "@/lib/types";
import { documentSchema, type DocumentValues } from "@/lib/validation";

/**
 * Upload a document (with a file), or edit the details of one. `replaces` uploads a new
 * version, starting from the details of the current one.
 */
export function DocumentForm({
  document,
  replaces,
  onSaved,
  onCancel,
}: {
  document?: ManagedDocument;
  replaces?: ManagedDocument;
  onSaved: (saved: ManagedDocument) => void;
  onCancel: () => void;
}) {
  const client = useQueryClient();
  const start = document ?? replaces;
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string>();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<DocumentValues>({
    resolver: zodResolver(documentSchema),
    defaultValues: {
      title: start?.title ?? "",
      category: start?.category ?? "",
      academic_period: document?.academic_period ?? "",
      description: start?.description ?? "",
    },
  });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    if (!document && !file) {
      setFileError("Choose a file.");
      return;
    }
    try {
      let saved: ManagedDocument;
      if (document) {
        saved = await api.patch<ManagedDocument>(`/admin/documents/${document.id}`, {
          ...values,
          academic_period: values.academic_period || null,
          description: values.description || null,
        });
      } else {
        const form = new FormData();
        for (const [name, value] of Object.entries(values)) if (value) form.set(name, value);
        form.set("file", file!);
        if (replaces) form.set("supersedes_id", replaces.id);
        saved = await api.post<ManagedDocument>("/admin/documents", form);
      }
      void client.invalidateQueries();
      onSaved(saved);
    } catch (error) {
      setFormError(
        applyServerErrors(error, setError, ["title", "category", "academic_period", "description"]),
      );
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-5">
      <FormError message={formError} />
      {!document && (
        <FileField
          label="File"
          accept=".pdf,.txt"
          hint="PDF or plain text. Scanned pages can't be read."
          error={fileError}
          onChange={(event) => {
            const chosen = event.target.files?.[0] ?? null;
            setFile(chosen);
            setFileError(
              chosen && !/\.(pdf|txt)$/i.test(chosen.name)
                ? "Only PDF and TXT files are supported."
                : undefined,
            );
          }}
        />
      )}
      <FormField
        label="Title"
        maxLength={200}
        error={errors.title?.message}
        {...register("title")}
      />
      <div className="grid gap-5 sm:grid-cols-2">
        <SelectField label="Category" error={errors.category?.message} {...register("category")}>
          <option value="">Choose a category</option>
          {Object.entries(DOCUMENT_CATEGORIES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        <FormField
          label="Academic period (optional)"
          placeholder="For example: 2026/27"
          maxLength={60}
          error={errors.academic_period?.message}
          {...register("academic_period")}
        />
      </div>
      <TextareaField
        label="Description (optional)"
        className="min-h-20"
        maxLength={2000}
        error={errors.description?.message}
        {...register("description")}
      />
      <div className="flex gap-2">
        <Button type="submit" size="lg" disabled={isSubmitting || Boolean(fileError && file)}>
          {isSubmitting ? (document ? "Saving…" : "Uploading…") : document ? "Save" : "Upload"}
        </Button>
        <Button type="button" variant="ghost" size="lg" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
