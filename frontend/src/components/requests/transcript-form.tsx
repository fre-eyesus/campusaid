"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormError } from "@/components/form-error";
import { FormField } from "@/components/form-field";
import { SelectField, TextareaField } from "@/components/shared/fields";
import { ErrorState, LoadingRows } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { applyServerErrors } from "@/lib/form-errors";
import { newIdempotencyKey } from "@/lib/format";
import type { Department, Transcript, TranscriptType, User } from "@/lib/types";
import { transcriptSchema, type TranscriptValues } from "@/lib/validation";

const FIELDS = [
  "request_type_id",
  "department_id",
  "program",
  "year_of_study",
  "purpose",
  "additional_information",
] as const;

type Props = { user: User; request?: Transcript; onSubmitted?: () => void };

export function TranscriptForm(props: Props) {
  const types = useQuery({
    queryKey: ["transcript-types"],
    queryFn: () => api.get<TranscriptType[]>("/transcript-request-types"),
  });
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: () => api.get<Department[]>("/departments"),
  });
  // The lists must exist before the form does, or its selects would lose their defaults.
  const error = types.error ?? departments.error;
  if (error) return <ErrorState error={error} />;
  if (!types.data || !departments.data) return <LoadingRows />;
  return <Form {...props} types={types.data} departments={departments.data} />;
}

function Form({
  user,
  request,
  onSubmitted,
  types,
  departments,
}: Props & {
  types: TranscriptType[];
  departments: Department[];
}) {
  const router = useRouter();
  const client = useQueryClient();
  const [idempotencyKey] = useState(newIdempotencyKey);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<TranscriptValues>({
    resolver: zodResolver(transcriptSchema),
    defaultValues: {
      request_type_id: request?.request_type.id ?? "",
      department_id: request
        ? (departments.find((d) => d.name === request.department_name)?.id ?? "unchanged")
        : (user.department?.id ?? ""),
      program: request?.program ?? "",
      year_of_study: request ? String(request.year_of_study) : "",
      purpose: request?.purpose ?? "",
      additional_information: request?.additional_information ?? "",
    },
  });

  const onSubmit = handleSubmit(async ({ department_id, ...values }) => {
    setFormError(null);
    const body = {
      ...values,
      year_of_study: Number(values.year_of_study),
      additional_information: values.additional_information || null,
    };
    try {
      const saved = request
        ? await api.patch<Transcript>(`/transcript-requests/${request.id}`, body)
        : await api.post<Transcript>(
            "/transcript-requests",
            { ...body, department_id },
            { headers: { "Idempotency-Key": idempotencyKey } },
          );
      await client.invalidateQueries();
      toast.success(request ? "Changes saved." : "Transcript request submitted.");
      router.replace(`/transcripts/${saved.id}`);
      onSubmitted?.();
    } catch (error) {
      setFormError(applyServerErrors(error, setError, FIELDS));
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="grid max-w-2xl gap-5">
      <FormError message={formError} />
      <dl className="grid gap-x-6 gap-y-2 rounded-lg border bg-muted/50 p-4 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">Name on the request</dt>
          <dd className="font-medium">{user.full_name}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Student ID</dt>
          <dd className="font-medium">{user.student_id}</dd>
        </div>
      </dl>
      <SelectField
        label="Request type"
        error={errors.request_type_id?.message}
        {...register("request_type_id")}
      >
        <option value="">Choose a type</option>
        {types.map((type) => (
          <option key={type.id} value={type.id}>
            {type.name}
          </option>
        ))}
      </SelectField>
      {!request && (
        <SelectField
          label="Department"
          error={errors.department_id?.message}
          {...register("department_id")}
        >
          <option value="">Choose your department</option>
          {departments.map((department) => (
            <option key={department.id} value={department.id}>
              {department.name}
            </option>
          ))}
        </SelectField>
      )}
      <div className="grid gap-5 sm:grid-cols-[1fr_10rem]">
        <FormField
          label="Academic programme"
          placeholder="For example: BSc Software Engineering"
          maxLength={120}
          error={errors.program?.message}
          {...register("program")}
        />
        <SelectField
          label="Year of study"
          error={errors.year_of_study?.message}
          {...register("year_of_study")}
        >
          <option value="">Choose</option>
          {Array.from({ length: 8 }, (_, i) => (
            <option key={i} value={i + 1}>
              Year {i + 1}
            </option>
          ))}
        </SelectField>
      </div>
      <TextareaField
        label="Purpose"
        hint="For example: scholarship application, employment, or transfer."
        maxLength={5000}
        error={errors.purpose?.message}
        {...register("purpose")}
      />
      <TextareaField
        label="Additional information (optional)"
        maxLength={5000}
        error={errors.additional_information?.message}
        {...register("additional_information")}
      />
      <div className="flex gap-2">
        <Button type="submit" size="lg" disabled={isSubmitting}>
          {isSubmitting ? "Saving…" : request ? "Save changes" : "Submit request"}
        </Button>
        <Button asChild variant="ghost" size="lg">
          <Link href={request ? `/transcripts/${request.id}` : "/transcripts"}>Cancel</Link>
        </Button>
      </div>
    </form>
  );
}
