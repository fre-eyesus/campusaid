"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

/** List filters kept in the URL, so they survive reloads, links, and the back button. */
export function useFilters() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  function set(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    // A new filter starts from the first page again.
    if (!("page" in changes)) next.delete("page");
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    const query = next.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  return {
    get: (key: string) => params.get(key) ?? "",
    page: Math.max(1, Number(params.get("page")) || 1),
    set,
  };
}
