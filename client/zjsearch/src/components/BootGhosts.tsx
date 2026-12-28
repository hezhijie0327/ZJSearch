// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The boot-ghost building blocks: the exact markup mirror of
    skeleton.html's shapes, styled by the shared `.zjs-boot*` geometry in
    styles/boot.css.  The server shell renders the same classes, and the
    client ghosts here (PageFallback in app.tsx, the overlay PanelSkeleton,
    ThreadGhost, the knowledge loading rows) assemble from these blocks —
    one CSS family keeps every boot handover shift-free.  Bars only: the
    labels are locale-owned, the geometry is not. */

/** ghost HeaderActions: the 36px circles of the real icon buttons — four
    of them (the live header is knowledge/preferences/install/theme/
    language, capability-gated; four bars keep the swap shift small) */
export function BootActions() {
  return (
    <div aria-hidden="true" className="zjs-boot-actions">
      <span className="zjs-skeleton zjs-boot-action" />
      <span className="zjs-skeleton zjs-boot-action" />
      <span className="zjs-skeleton zjs-boot-action" />
      <span className="zjs-skeleton zjs-boot-action" />
    </div>
  );
}

/** the segment-tab card (knowledge's 6-way tablist, preferences' 6 tabs) */
export function BootTabCard({ tabs = 6, className }: { tabs?: number; className?: string }) {
  return (
    <div aria-hidden="true" className={`zjs-boot-k-tabs${className ? ` ${className}` : ""}`}>
      {Array.from({ length: tabs }, (_, i) => (
        <span className="zjs-skeleton zjs-boot-k-tab" key={i} />
      ))}
    </div>
  );
}

/** the knowledge search box (rounded-2xl card, h-7 input line) */
export function BootSearchCard() {
  return (
    <div aria-hidden="true" className="zjs-boot-k-search">
      <span className="zjs-skeleton zjs-boot-k-q" />
    </div>
  );
}

/** the directory-row card: default thread-row anatomy (py-5 rows over a
    divide-y rounded-2xl card); variant="cards" mirrors the compact shared
    DefaultCard source cards (p-3 natural-height shells on the URL / title /
    2-line / engines bar track) for the knowledge source listing. */
export function BootRowsCard({ rows = 4, variant = "rows" }: { rows?: number; variant?: "rows" | "cards" }) {
  if (variant === "cards") {
    return (
      <div aria-busy="true" className="zjs-boot-k-card-list">
        {Array.from({ length: rows }, (_, i) => (
          <div className="zjs-boot-k-card" key={i}>
            <span className="zjs-skeleton zjs-boot-w40" />
            <span className="zjs-skeleton zjs-boot-title" />
            <span className="zjs-skeleton zjs-boot-line" />
            <span className="zjs-skeleton zjs-boot-line2" />
            <span className="zjs-skeleton zjs-boot-pill" />
          </div>
        ))}
      </div>
    );
  }
  return (
    <div aria-busy="true" className="zjs-boot-k-rows">
      {Array.from({ length: rows }, (_, i) => (
        <div className="zjs-boot-k-row" key={i}>
          <span className="zjs-skeleton zjs-boot-k-row-title" />
          <span className="zjs-skeleton zjs-boot-k-row-sub" />
          <span className="zjs-skeleton zjs-boot-k-row-meta" />
        </div>
      ))}
    </div>
  );
}

/** the directory's TagGraphCard ghost above the thread rows (header row +
    rounded-card canvas card with the graph footprint and hint line) so the
    directory rows start at their loaded y */
export function BootTagGraph() {
  return (
    <div aria-hidden="true" className="zjs-boot-k-graph">
      <div className="zjs-boot-k-graph-head">
        <span className="zjs-skeleton zjs-boot-k-graph-title" />
        <span className="zjs-skeleton zjs-boot-k-graph-btn" />
      </div>
      <div className="zjs-boot-k-graph-body">
        <div className="zjs-boot-k-graph-card">
          <div className="zjs-boot-k-graph-inner">
            <div className="zjs-skeleton zjs-boot-k-graph-canvas" />
            <div className="zjs-skeleton zjs-boot-k-graph-hint" />
          </div>
        </div>
      </div>
    </div>
  );
}

/** preferences' setting rows: label + boxed control */
export function BootPrefsRows() {
  return (
    <div aria-hidden="true" className="zjs-boot-prefs-rows">
      {Array.from({ length: 5 }, (_, i) => (
        <div className="zjs-boot-prefs-row" key={i}>
          <span className="zjs-skeleton zjs-boot-prefs-label" />
          <span className="zjs-skeleton zjs-boot-prefs-control" />
        </div>
      ))}
    </div>
  );
}

/** the engine-stats table ghost (muted header row + hairline rows over the
    loaded page's five columns) */
export function BootStatsTable() {
  const cells = ["is-w1", "is-w2", "is-w3", "is-w4", "is-w5"];
  return (
    <div aria-hidden="true" className="zjs-boot-stats">
      <div className="zjs-boot-stats-row is-head">
        {cells.map((w) => (
          <span className={`zjs-skeleton zjs-boot-stats-cell ${w}`} key={w} />
        ))}
      </div>
      {Array.from({ length: 7 }, (_, i) => (
        <div className="zjs-boot-stats-row" key={i}>
          {cells.map((w) => (
            <span className={`zjs-skeleton zjs-boot-stats-cell ${w}`} key={w} />
          ))}
        </div>
      ))}
    </div>
  );
}

/** the doc heading bar + prose lines (InfoPage's article rhythm) */
export function BootDocTitle() {
  return <span className="zjs-skeleton zjs-boot-doc-title" />;
}

export function BootProse() {
  return (
    <div aria-hidden="true" className="zjs-boot-doc-rows">
      <span className="zjs-skeleton zjs-boot-doc-line" />
      <span className="zjs-skeleton zjs-boot-doc-line" />
      <span className="zjs-skeleton zjs-boot-doc-line" />
      <span className="zjs-skeleton zjs-boot-doc-line" />
      <span className="zjs-skeleton zjs-boot-doc-line" />
    </div>
  );
}

/** the homepage hero (IndexPage): the centered greeting line, then the ask
 *  card with its controls row — the home page's ghost while a drawer page's
 *  address resolves to it (skeleton.html's hero shape, same classes) */
export function BootHero() {
  return (
    <div className="zjs-boot-hero">
      <div className="zjs-boot-hero-greet">
        <span className="zjs-skeleton zjs-boot-hero-greet-bar" />
      </div>
      <div aria-hidden="true" className="zjs-boot-hero-card">
        <span className="zjs-skeleton zjs-boot-hero-q" />
        <div className="zjs-boot-hero-foot">
          <span className="zjs-skeleton zjs-boot-hero-chip" />
          <span className="zjs-skeleton zjs-boot-hero-chip is-short" />
          <span className="zjs-skeleton zjs-boot-hero-dot" />
        </div>
      </div>
    </div>
  );
}

/** the AI run head: the real title when it is known at boot (the
    takeover's query), a holding bar otherwise (the thread page restores
    its title from the server store) */
export function BootRunHead({ title }: { title?: string }) {
  return (
    <div>
      {title !== undefined ? (
        <div className="zjs-boot-ai-title">{title}</div>
      ) : (
        <span className="zjs-skeleton zjs-boot-ai-title-bar" />
      )}
      <div aria-hidden="true" className="zjs-boot-ai-process">
        <span className="zjs-skeleton zjs-boot-ai-glyph" />
        <span className="zjs-skeleton zjs-boot-ai-label" />
        <span className="zjs-skeleton zjs-boot-ai-count" />
      </div>
      {/* the phase strip's ghost: THREE segments (plan→search→write) */}
      <div aria-hidden="true" className="zjs-boot-ai-phases">
        {[0, 1, 2].map((i) => (
          <span className="zjs-boot-ai-phase" key={i}>
            <span className="zjs-boot-ai-phase-dot" />
            <span className="zjs-skeleton zjs-boot-ai-phase-bar" />
          </span>
        ))}
      </div>
      {/* the research box at zero events holds ONLY the planning note */}
      <div aria-hidden="true" className="zjs-boot-ai-box">
        <span className="zjs-skeleton zjs-boot-ai-note" />
      </div>
    </div>
  );
}

/** the run's sources rail: AiSearchSourcesSkeleton's exact footprint —
    ONE column of four 150px cells at every width */
export function BootSourceRail() {
  return (
    <div aria-hidden="true" className="zjs-boot-ai-side">
      <div className="zjs-boot-ai-src-head">
        <span className="zjs-skeleton zjs-boot-ai-src-glyph" />
        <span className="zjs-skeleton zjs-boot-ai-src-title" />
      </div>
      {[0, 1, 2, 3].map((i) => (
        <span className="zjs-skeleton zjs-boot-ai-src" key={i} />
      ))}
    </div>
  );
}

/** the run ghost's two-column band: head full-width, then the rail level
    with the (empty) lead column from lg — the real run section's layout */
export function BootRunBody({ title }: { title?: string }) {
  return (
    <>
      <BootRunHead title={title} />
      <div aria-hidden="true" className="zjs-boot-ai-cols">
        <div className="zjs-boot-ai-lead" />
        <BootSourceRail />
      </div>
    </>
  );
}
