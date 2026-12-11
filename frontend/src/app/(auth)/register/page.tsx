import type { Metadata } from "next";

import { RegisterForm } from "@/components/auth/register-form";

import { AuthCard } from "../auth-card";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <AuthCard
      title="Create a student account"
      description="Staff and administrator accounts are created by the university."
    >
      <RegisterForm />
    </AuthCard>
  );
}
