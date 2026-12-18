// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** Shared client-side paging for the knowledge drawer's list tabs: a fixed
    page size and a safe 0-based page slice that clamps when the list
    shrinks (e.g. a deletion) and resets when the query/filter changes. */

import { useEffect, useState } from "react";

export const KNOWLEDGE_PAGE_SIZE = 6;

export function usePaged<T>(
  items: T[],
  resetKey = "",
  pageSize: number = KNOWLEDGE_PAGE_SIZE,
): { page: number; pages: number; items: T[]; setPage: (page: number) => void } {
  const [page, setPage] = useState(0);
  // biome-ignore lint/correctness/useExhaustiveDependencies: resetKey is the trigger, not a read
  useEffect(() => {
    setPage(0);
  }, [resetKey]);
  const pages = Math.max(1, Math.ceil(items.length / pageSize));
  const safePage = Math.min(page, pages - 1);
  const start = safePage * pageSize;
  return {
    page: safePage,
    pages,
    items: items.slice(start, start + pageSize),
    setPage,
  };
}
