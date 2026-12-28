// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { useEffect, useState } from "react";
import { useRouter } from "@/lib/router.tsx";
import { isPendingSearchData } from "@/lib/types.ts";

/** A classic search's "in flight" face: true from the submit until the
    landing payload applies — the navigation-latency window (the spinner
    on the search disc) AND the streamed skeleton phase after it (the
    engines are still running). `markSubmitted` gates the state on a real
    submit, so unrelated router loads (opening a drawer, back/forward)
    never spin the disc; a submit that starts no navigation (same-url
    no-op) stands down on its own. */
export function useNavPending(): { pending: boolean; markSubmitted: () => void } {
  const { loading, data } = useRouter();
  const [submitted, setSubmitted] = useState(false);
  const pending = submitted && (loading || isPendingSearchData(data));
  useEffect(() => {
    if (submitted && !pending) {
      // the navigation never started, or the landing payload just
      // applied: stand the disc back down
      const timer = window.setTimeout(() => setSubmitted(false), 400);
      return () => {
        window.clearTimeout(timer);
      };
    }
  }, [submitted, pending]);
  return {
    markSubmitted: () => {
      setSubmitted(true);
    },
    pending,
  };
}
