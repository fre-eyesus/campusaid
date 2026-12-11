import type { Metadata } from "next";

import { LoginForm } from "@/components/auth/login-form";

import { AuthCard } from "../auth-card";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <AuthCard title="Sign in" description="Use your CampusAid account to continue.">
      <LoginForm />
    </AuthCard>
  );
}
