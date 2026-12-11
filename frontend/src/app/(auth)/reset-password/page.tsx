import type { Metadata } from "next";

import { ResetPasswordForm } from "@/components/auth/password-recovery-forms";

import { AuthCard } from "../auth-card";

export const metadata: Metadata = { title: "Choose a new password" };

export default function ResetPasswordPage() {
  return (
    <AuthCard
      title="Choose a new password"
      description="After you save it, you'll be signed out everywhere else."
    >
      <ResetPasswordForm />
    </AuthCard>
  );
}
