"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormError } from "@/components/form-error";
import { FormField, PasswordField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { ME_QUERY_KEY } from "@/lib/auth";
import { applyServerErrors } from "@/lib/form-errors";
import { ROLE_LABELS, type Department, type User } from "@/lib/types";
import {
  changePasswordSchema,
  PASSWORD_MIN,
  profileSchema,
  type ChangePasswordValues,
  type ProfileValues,
} from "@/lib/validation";

function ReadOnly({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="grid gap-1">
      <span className="text-sm font-medium">{label}</span>
      <span className="text-sm">{value}</span>
      <span className="text-xs text-muted-foreground">{note}</span>
    </div>
  );
}

export function ProfileForm({ user }: { user: User }) {
  const queryClient = useQueryClient();
  const isStudent = user.role === "student";
  const [formError, setFormError] = useState<string | null>(null);
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: () => api.get<Department[]>("/departments"),
    enabled: isStudent,
  });
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: { full_name: user.full_name, department_id: user.department?.id ?? "" },
  });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    const body: Record<string, string> = { full_name: values.full_name };
    if (isStudent && values.department_id) body.department_id = values.department_id;
    try {
      const updated = await api.patch<User>("/users/me", body);
      queryClient.setQueryData(ME_QUERY_KEY, updated);
      reset({ full_name: updated.full_name, department_id: updated.department?.id ?? "" });
      toast.success("Profile saved.");
    } catch (error) {
      setFormError(applyServerErrors(error, setError, ["full_name", "department_id"]));
    }
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">Personal details</h2>
        </CardTitle>
        <CardDescription>
          Keep your details current so requests reach the right office.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} noValidate className="grid gap-5">
          <FormError message={formError} />
          <FormField
            label="Full name"
            autoComplete="name"
            error={errors.full_name?.message}
            {...register("full_name")}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <ReadOnly
              label="Email"
              value={user.email}
              note="Contact an administrator to change it."
            />
            <ReadOnly
              label="Role"
              value={ROLE_LABELS[user.role]}
              note="Roles are assigned by administrators."
            />
            {user.student_id && (
              <ReadOnly
                label="Student ID"
                value={user.student_id}
                note="Student IDs can't be changed."
              />
            )}
            {!isStudent && (
              <ReadOnly
                label="Department"
                value={user.department?.name ?? "Not assigned"}
                note="Staff departments are set by administrators."
              />
            )}
          </div>
          {isStudent && (
            <div className="grid gap-1.5">
              <Label htmlFor="department_id">Department</Label>
              <select
                id="department_id"
                className="h-10 rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
                disabled={departments.isPending}
                aria-describedby="department-hint"
                {...register("department_id")}
              >
                <option value="">
                  {departments.isPending ? "Loading…" : "Select your department"}
                </option>
                {departments.data?.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
              <p id="department-hint" className="text-xs text-muted-foreground">
                {departments.isError
                  ? "Departments couldn't be loaded. Refresh to try again."
                  : departments.data?.length === 0
                    ? "No departments have been set up yet."
                    : "Used to route your inquiries and transcript requests."}
              </p>
            </div>
          )}
          <div>
            <Button type="submit" disabled={isSubmitting || !isDirty}>
              {isSubmitting ? "Saving…" : "Save changes"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

export function ChangePasswordForm() {
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ChangePasswordValues>({ resolver: zodResolver(changePasswordSchema) });

  const onSubmit = handleSubmit(async ({ current_password, new_password }) => {
    setFormError(null);
    try {
      await api.post<void>("/users/me/password", { current_password, new_password });
      reset({ current_password: "", new_password: "", new_password_confirm: "" });
      toast.success("Password changed. Other devices have been signed out.");
    } catch (error) {
      setFormError(applyServerErrors(error, setError, ["current_password", "new_password"]));
    }
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2 className="text-lg font-semibold">Change password</h2>
        </CardTitle>
        <CardDescription>Changing your password signs you out on other devices.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} noValidate className="grid gap-5">
          <FormError message={formError} />
          <PasswordField
            label="Current password"
            autoComplete="current-password"
            error={errors.current_password?.message}
            {...register("current_password")}
          />
          <PasswordField
            label="New password"
            autoComplete="new-password"
            hint={`At least ${PASSWORD_MIN} characters, using three of: lowercase, uppercase, numbers, symbols.`}
            error={errors.new_password?.message}
            {...register("new_password")}
          />
          <PasswordField
            label="Confirm new password"
            autoComplete="new-password"
            error={errors.new_password_confirm?.message}
            {...register("new_password_confirm")}
          />
          <div>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? "Updating…" : "Update password"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
