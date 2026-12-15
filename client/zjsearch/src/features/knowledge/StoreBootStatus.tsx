// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The store boot's transparent face: PGlite's cold boot downloads the
    engine (~16.6 MB) and initialises the IndexedDB file before the schema
    lands -- minutes on a slow link -- and the degraded/failed verdicts
    used to be silent (an empty library read exactly like "no records").
    The card turns the phase machine (lib/pglite.ts) into what the user
    needs: what is happening, how long it usually takes, how long it has
    taken, the live transfer (bytes + speed when the worker reports them),
    and the retry that re-runs the boot.

    It lives in the knowledge drawer's body (the library is the store's
    own surface); the header's Library icon carries the at-a-glance dot.
    Nothing renders while the store is ready. */

import { formatFilesize, Meter } from "@hezhijie0327/zjdesign";
import { BTN_OUTLINE, CARD, cn, META } from "@hezhijie0327/zjdesign/styles";
import { Database, RotateCw } from "lucide-react";
import { useEffect, useState } from "react";
import { useT } from "@/lib/i18n/instance.ts";
import { PG_COLD_BYTES, pgBootEtaSeconds, pgDownloadPercent, retryPgBoot } from "@/lib/pglite.ts";
import { usePgBoot } from "@/lib/usePgBoot.ts";

export function StoreBootStatus() {
  const t = useT();
  const boot = usePgBoot();
  const active = boot.phase === "booting" || boot.phase === "schema";

  // a warm boot finishes in well under a second -- hold the card back so
  // the common case never flashes a loading row
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!active) {
      setArmed(false);
      return;
    }
    const id = window.setTimeout(() => setArmed(true), 400);
    return () => window.clearTimeout(id);
  }, [active]);

  // the elapsed clock ticks once a second while the boot runs
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) {
      return;
    }
    setNow(Date.now());
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [active]);

  if (boot.phase === "idle" || boot.phase === "ready") {
    return null;
  }
  if (active && !armed) {
    return null;
  }

  const failed = boot.phase === "failed";
  // the estimate belongs to the OPEN phase (download+initdb); the schema
  // pass is a short fixed tail, not another cold-boot wait
  const eta = active ? (boot.phase === "schema" ? 5 : pgBootEtaSeconds(boot.cold)) : 0;
  const elapsed = boot.startedAt ? Math.max(0, Math.round((now - boot.startedAt) / 1000)) : 0;
  // the worker reports its engine assets' own bytes (pglite.worker.ts) --
  // that reading is the REAL percentage; until its first chunk the bar
  // rides the estimate, and the schema pass jumps it forward
  const download = boot.download;
  const realPercent = pgDownloadPercent(download);
  const progress =
    boot.phase === "schema"
      ? Math.min(92, 72 + Math.floor(elapsed / 4))
      : (realPercent ?? Math.min(60, Math.round(5 + (elapsed / Math.max(1, eta)) * 55)));
  const rate = download && download.rate > 0 ? download.rate : 0;
  const slow = boot.phase === "booting" && elapsed > eta * 1.5 + 5;
  // the transfer line: real bytes + the windowed speed while downloading,
  // otherwise the estimate (or the slow warning)
  const transferLine =
    boot.phase === "booting" && download && download.loaded > 0
      ? `${formatFilesize(download.loaded) ?? "0 B"} / ${formatFilesize(PG_COLD_BYTES) ?? "--"}${
          rate ? ` · ${formatFilesize(rate) ?? "--"}/s` : ""
        }`
      : slow
        ? t("store_boot_slow")
        : t("store_boot_eta", { n: eta });

  return (
    <div className={cn(CARD, "mt-3 p-4", !active && "border-danger/40")} role={active ? "status" : "alert"}>
      <div className="flex items-start gap-3">
        <span
          className={cn(
            "grid size-9 shrink-0 place-items-center rounded-full",
            active ? "bg-accent-soft text-accent" : "bg-danger/10 text-danger",
          )}
        >
          <Database aria-hidden="true" className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-3">
            <p className="min-w-0 text-sm font-medium text-ink">
              {active ? t("store_boot_title") : failed ? t("store_boot_failed") : t("store_boot_degraded")}
            </p>
            {active ? (
              <span className="shrink-0 font-mono text-xs text-ink-3 tabular-nums">
                {t("store_boot_elapsed", { n: elapsed })}
              </span>
            ) : null}
          </div>

          {active ? (
            <>
              <p className="mt-1 text-xs leading-relaxed text-ink-2">
                {boot.phase === "schema"
                  ? t("store_boot_schema")
                  : boot.cold
                    ? t("store_boot_cold")
                    : t("store_boot_opening")}
              </p>
              <Meter
                fillClassName="bg-accent transition-[width] dur-base"
                max={100}
                trackClassName="mt-2 block h-1 w-full"
                value={progress}
              />
              <p className="mt-1.5 font-mono text-[11px] text-ink-3 tabular-nums">{transferLine}</p>
            </>
          ) : (
            <>
              <p className="mt-1 text-xs leading-relaxed text-ink-2">
                {failed ? t("store_boot_failed_body") : t("store_boot_degraded_body")}
              </p>
              {boot.error ? <p className={cn(META, "mt-1 break-words")}>{boot.error}</p> : null}
              <button className={cn(BTN_OUTLINE, "mt-3")} onClick={() => retryPgBoot()} type="button">
                <RotateCw aria-hidden="true" className="size-4" />
                {t("store_boot_retry")}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
