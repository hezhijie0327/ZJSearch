// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { useInView } from "@hezhijie0327/zjdesign/hooks";
import { useEffect } from "react";
import { useT } from "@/lib/i18n/instance.ts";

export function InfiniteScrollSentinel({
  onNext,
  error,
  loading,
}: {
  onNext: () => void;
  error: boolean;
  loading: boolean;
}) {
  const { inView, ref } = useInView<HTMLDivElement>({ rootMargin: "320px" });
  const t = useT();
  useEffect(() => {
    if (inView) {
      onNext();
    }
  }, [inView, onNext]);

  if (error) {
    return <p className="py-4 text-center text-sm text-danger">{t("error_loading_next_page")}</p>;
  }
  return (
    <div aria-busy={loading} className="flex justify-center py-6" ref={ref}>
      {/* the spinner only spins while a page is actually loading — an idle
          sentinel stays a quiet spacer so the eye isn't teased by a fake
          progress indicator */}
      {loading ? (
        <div className="size-6 animate-spin-slow rounded-full border-2 border-line border-t-accent-strong" />
      ) : null}
    </div>
  );
}
