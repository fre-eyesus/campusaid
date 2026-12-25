"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import { useForm } from "react-hook-form";

import { FormError, FormSuccess } from "@/components/form-error";
import { FormField, PasswordField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { applyServerErrors } from "@/lib/form-errors";
import type { MessageResponse } from "@/lib/types";
import {
  forgotPasswordSchema,
  PASSWORD_MIN,
  resetPasswordSchema,
  type ForgotPasswordValues,
  type ResetPasswordValues,
} from "@/lib/validation";

export function ForgotPasswordForm() {
  const [sent, setSent] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ForgotPasswordValues>({ resolver: zodResolver(forgotPasswordSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const response = await api.post<MessageResponse>("/auth/forgot-password", values);
      setSent(response.message);
    } catch (error) {
      setFormError(applyServerErrors(error, setError, ["email"]));
    }
  });

  if (sent) {
    return (
      <div className="grid gap-4">
        <FormSuccess message={sent} />
        <p className="text-sm text-muted-foreground">
          The link expires after a short time. Check your spam folder if you don&apos;t see it.
        </p>
        <Link href="/login" className="text-sm font-medium text-primary hover:underline">
          Back to sign in
        </Link>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-4">
      <FormError message={formError} />
      <FormField
        label="Email"
        type="email"
        autoComplete="email"
        error={errors.email?.message}
        {...register("email")}
      />
      <Button type="submit" size="lg" className="h-10" disabled={isSubmitting}>
        {isSubmitting ? "Sending…" : "Send reset link"}
      </Button>
      <Link href="/login" className="text-center text-sm font-medium text-primary hover:underline">
        Back to sign in
      </Link>
    </form>
  );
}

let capturedToken: string | null | undefined;

/** Read the token from the URL fragment once, then remove it from the address bar. */
function readResetToken(): string | null {
  if (capturedToken === undefined) {
    capturedToken = new URLSearchParams(window.location.hash.slice(1)).get("token");
    if (capturedToken) window.history.replaceState(null, "", window.location.pathname);
  }
  return capturedToken;
}

const noSubscription = () => () => {};

/**
 * The reset token travels in the URL fragment, which browsers never send to servers or
 * in Referer headers. It is undefined during server rendering.
 */
function useResetToken(): string | null | undefined {
  return useSyncExternalStore(noSubscription, readResetToken, () => undefined);
}

export function ResetPasswordForm() {
  const token = useResetToken();
  const [done, setDone] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ResetPasswordValues>({ resolver: zodResolver(resetPasswordSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const response = await api.post<MessageResponse>("/auth/reset-password", {
        ...values,
        token,
      });
      reset();
      setDone(response.message);
    } catch (error) {
      setFormError(applyServerErrors(error, setError, ["new_password", "new_password_confirm"]));
    }
  });

  if (token === undefined) return null;
  if (token === null) {
    return (
      <div className="grid gap-4">
        <FormError message="This reset link is incomplete. Open the link from your email again, or request a new one." />
        <Link href="/forgot-password" className="text-sm font-medium text-primary hover:underline">
          Request a new link
        </Link>
      </div>
    );
  }
  if (done) {
    return (
      <div className="grid gap-4">
        <FormSuccess message={done} />
        <Button asChild size="lg" className="h-10">
          <Link href="/login">Sign in</Link>
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-4">
      <FormError message={formError} />
      {formError && (
        <Link href="/forgot-password" className="text-sm font-medium text-primary hover:underline">
          Request a new link
        </Link>
      )}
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
      <Button type="submit" size="lg" className="h-10" disabled={isSubmitting}>
        {isSubmitting ? "Saving…" : "Set new password"}
      </Button>
    </form>
  );
}
