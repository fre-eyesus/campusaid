"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api";

export const errorMessage = (error: unknown) =>
  error instanceof ApiError ? error.message : "That didn't work. Please try again.";

/** Run a one-click change, then refresh whatever is on screen. */
export function useAction<T = void>(run: (input: T) => Promise<unknown>, success: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => {
      toast.success(success);
      void client.invalidateQueries();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
}
