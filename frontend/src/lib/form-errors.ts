import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError, fieldErrors } from "@/lib/api";

/**
 * Apply backend field errors to the form and return a message for the form-level
 * alert (or null when every problem was attached to a field).
 */
export function applyServerErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  knownFields: readonly Path<T>[],
): string | null {
  const fields = fieldErrors(error);
  let unmatched = false;
  for (const [field, message] of Object.entries(fields)) {
    if ((knownFields as readonly string[]).includes(field)) {
      setError(field as Path<T>, { type: "server", message });
    } else {
      unmatched = true;
    }
  }
  if (Object.keys(fields).length > 0 && !unmatched) return null;
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}
