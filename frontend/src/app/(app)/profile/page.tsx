"use client";

import { RequireAuth } from "@/components/layout/require-auth";

import { ChangePasswordForm, ProfileForm } from "./profile-forms";

export default function ProfilePage() {
  return (
    <RequireAuth>
      {(user) => (
        <div className="grid max-w-2xl gap-6">
          <div>
            <h1 className="text-3xl font-semibold">Profile</h1>
            <p className="mt-2 text-muted-foreground">Manage your account details and password.</p>
          </div>
          <ProfileForm user={user} />
          <ChangePasswordForm />
        </div>
      )}
    </RequireAuth>
  );
}
