"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError } from "@/lib/api";
import type { SessionResponse, User } from "@/lib/types";

export const ME_QUERY_KEY = ["auth", "me"] as const;

/** The signed-in user, or null when there is no valid session. */
export function useCurrentUser() {
  return useQuery<User | null>({
    queryKey: ME_QUERY_KEY,
    queryFn: async () => {
      try {
        return await api.get<User>("/auth/me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
    staleTime: 60_000,
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
  });
}

/** Store a freshly started session so the app doesn't refetch /auth/me. */
export function useSetSession() {
  const queryClient = useQueryClient();
  return (session: SessionResponse) => queryClient.setQueryData(ME_QUERY_KEY, session.user);
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<void>("/auth/logout"),
    onSettled: () => {
      // A full page load, so no page, form, or cached data of this user stays in memory.
      queryClient.clear();
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/login");
    },
  });
}
