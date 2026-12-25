"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormError } from "@/components/form-error";
import { FormField, PasswordField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useSetSession } from "@/lib/auth";
import { applyServerErrors } from "@/lib/form-errors";
import { homePathFor, type SessionResponse } from "@/lib/types";
import { PASSWORD_MIN, registerSchema, type RegisterValues } from "@/lib/validation";

const FIELDS = ["full_name", "student_id", "email", "password", "password_confirm"] as const;

export function RegisterForm() {
  const router = useRouter();
  const setSession = useSetSession();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({ resolver: zodResolver(registerSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const session = await api.post<SessionResponse>("/auth/register", values);
      setSession(session);
      // The page is kept alive in the background, so don't leave a password in it.
      reset();
      router.replace(homePathFor(session.user.role));
    } catch (error) {
      setFormError(applyServerErrors(error, setError, FIELDS));
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-4">
      <FormError message={formError} />
      <FormField
        label="Full name"
        autoComplete="name"
        error={errors.full_name?.message}
        {...register("full_name")}
      />
      <FormField
        label="Student ID"
        autoComplete="off"
        placeholder="e.g. UGR/1234/15"
        error={errors.student_id?.message}
        {...register("student_id")}
      />
      <FormField
        label="University email"
        type="email"
        autoComplete="email"
        error={errors.email?.message}
        {...register("email")}
      />
      <PasswordField
        label="Password"
        autoComplete="new-password"
        hint={`At least ${PASSWORD_MIN} characters, using three of: lowercase, uppercase, numbers, symbols.`}
        error={errors.password?.message}
        {...register("password")}
      />
      <PasswordField
        label="Confirm password"
        autoComplete="new-password"
        error={errors.password_confirm?.message}
        {...register("password_confirm")}
      />
      <Button type="submit" size="lg" className="h-10" disabled={isSubmitting}>
        {isSubmitting ? "Creating account…" : "Create account"}
      </Button>
      <p className="text-center text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link href="/login" className="font-medium text-primary hover:underline">
          Sign in
        </Link>
      </p>
    </form>
  );
}
