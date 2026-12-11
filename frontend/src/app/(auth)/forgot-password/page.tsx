import type { Metadata } from "next";

import { ForgotPasswordForm } from "@/components/auth/password-recovery-forms";

import { AuthCard } from "../auth-card";

export const metadata: Metadata = { title: "Forgot password" };

export default function ForgotPasswordPage() {
  return (
    <AuthCard
      title="Reset your password"
      description="Enter your account email and we'll send you a link to choose a new password."
    >
      <ForgotPasswordForm />
    </AuthCard>
  );
}
