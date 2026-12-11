"use client";

import { LoaderCircle } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { FormError } from "@/components/form-error";
import { useCurrentUser } from "@/lib/auth";
import { homePathFor, type Role, type User } from "@/lib/types";

/**
 * Shows children only to a signed-in user with an allowed role. This is for navigation
 * only; the backend enforces every permission itself.
 */
export function RequireAuth({
  roles,
  children,
}: {
  roles?: readonly Role[];
  children: (user: User) => ReactNode;
}) {
  const { data: user, isPending, isError } = useCurrentUser();
  const router = useRouter();
  const pathname = usePathname();
  const allowed = !!user && (!roles || roles.includes(user.role));

  useEffect(() => {
    if (isPending || isError) return;
    if (!user) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (!allowed) {
      router.replace(homePathFor(user.role));
    }
  }, [user, isPending, isError, allowed, pathname, router]);

  if (isError) {
    return (
      <div className="mx-auto w-full max-w-md p-6">
        <FormError message="We couldn't load your account. Check your connection and refresh the page." />
      </div>
    );
  }
  if (!allowed || !user) {
    return (
      <div
        role="status"
        className="flex flex-1 items-center justify-center gap-2 p-16 text-muted-foreground"
      >
        <LoaderCircle className="size-5 animate-spin" aria-hidden />
        <span>Loading your account…</span>
      </div>
    );
  }
  return <>{children(user)}</>;
}
