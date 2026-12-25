"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { FormError } from "@/components/form-error";
import { FormField, PasswordField } from "@/components/form-field";
import { SelectField } from "@/components/shared/fields";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { api } from "@/lib/api";
import { applyServerErrors } from "@/lib/form-errors";
import type { Department, User } from "@/lib/types";
import { PASSWORD_MIN, staffSchema, type StaffValues } from "@/lib/validation";

const FIELDS = ["full_name", "email", "role", "department_id", "password"] as const;

/** Create a staff or administrator account, or edit any account. */
export function UserDialog({
  user,
  isSelf = false,
  departments,
  children,
}: {
  user?: User;
  isSelf?: boolean;
  departments: Department[];
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{user ? `Edit ${user.full_name}` : "New staff account"}</DialogTitle>
          <DialogDescription>
            {user ? user.email : "Students create their own accounts."}
          </DialogDescription>
        </DialogHeader>
        <UserForm
          user={user}
          isSelf={isSelf}
          departments={departments}
          onDone={() => setOpen(false)}
        />
      </DialogContent>
    </Dialog>
  );
}

function UserForm({
  user,
  isSelf,
  departments,
  onDone,
}: {
  user?: User;
  isSelf: boolean;
  departments: Department[];
  onDone: () => void;
}) {
  const client = useQueryClient();
  const isStudent = user?.role === "student";
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<StaffValues>({
    // An existing account keeps its email and password, so they aren't checked again.
    resolver: zodResolver(
      user ? staffSchema.extend({ email: z.string(), password: z.string() }) : staffSchema,
    ),
    defaultValues: {
      full_name: user?.full_name ?? "",
      email: user?.email ?? "",
      role: user?.role === "admin" ? "admin" : "staff",
      department_id: user?.department?.id ?? "",
      password: "",
      can_manage_documents: user?.can_manage_documents ?? false,
    },
  });
  const role = useWatch({ control, name: "role" });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    if (!isStudent && values.role === "staff" && !values.department_id) {
      setError("department_id", { message: "Choose a department." });
      return;
    }
    const body: Record<string, unknown> = {
      full_name: values.full_name,
      department_id: values.department_id || null,
    };
    if (!isStudent) {
      body.can_manage_documents = values.role === "staff" && values.can_manage_documents;
      if (!isSelf) body.role = values.role;
    }
    try {
      if (user) await api.patch(`/admin/users/${user.id}`, body);
      else
        await api.post("/admin/users", { ...body, email: values.email, password: values.password });
      toast.success(user ? "Changes saved." : "Account created.");
      void client.invalidateQueries();
      onDone();
    } catch (error) {
      setFormError(applyServerErrors(error, setError, FIELDS));
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-4">
      <FormError message={formError} />
      <FormField label="Full name" error={errors.full_name?.message} {...register("full_name")} />
      {!user && (
        <FormField
          label="Email"
          type="email"
          autoComplete="off"
          error={errors.email?.message}
          {...register("email")}
        />
      )}
      {!isStudent && !isSelf && (
        <SelectField
          label="Role"
          hint={
            role === "admin"
              ? "Administrators can manage every account, document, and request."
              : undefined
          }
          {...register("role")}
        >
          <option value="staff">Department staff</option>
          <option value="admin">Administrator</option>
        </SelectField>
      )}
      <SelectField
        label={role === "staff" && !isStudent ? "Department" : "Department (optional)"}
        error={errors.department_id?.message}
        {...register("department_id")}
      >
        <option value="">None</option>
        {departments.map((department) => (
          <option key={department.id} value={department.id}>
            {department.name}
          </option>
        ))}
      </SelectField>
      {!isStudent && role === "staff" && (
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-primary"
            {...register("can_manage_documents")}
          />
          Can upload, approve, and withdraw official documents
        </label>
      )}
      {!user && (
        <PasswordField
          label="Temporary password"
          autoComplete="new-password"
          hint={`At least ${PASSWORD_MIN} characters. Ask them to change it after signing in.`}
          error={errors.password?.message}
          {...register("password")}
        />
      )}
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Saving…" : user ? "Save changes" : "Create account"}
        </Button>
      </DialogFooter>
    </form>
  );
}
