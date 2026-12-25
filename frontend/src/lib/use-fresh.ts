"use client";

import { useCallback, useState } from "react";

/**
 * A `key` that starts a form over. Next.js keeps recently visited pages alive with their
 * state, so without this a submitted form would come back filled in, with the same one-time
 * key, and the server would take the next submission for a repeat of the last one.
 */
export function useFresh(): [number, () => void] {
  const [key, setKey] = useState(0);
  return [key, useCallback(() => setKey((current) => current + 1), [])];
}
