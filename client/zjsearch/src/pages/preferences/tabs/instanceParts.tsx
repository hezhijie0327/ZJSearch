// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The About tab's instance + license bodies: the live server description
    (version, engine / category / plugin counts, the configurable URLs)
    read from ``GET /api/v1/config``, and the two license texts.  The old
    ``/info/<locale>/…`` pages are gone -- the deployment describes itself
    through the API, never through rendered markdown documents.
 */

import { Tooltip } from "@hezhijie0327/zjdesign";
import { cn, ICON_TILE_SOFT } from "@hezhijie0327/zjdesign/styles";
import type { LucideIcon } from "lucide-react";
import { BookOpen, Bug, Code, ExternalLink, Heart, Link, Mail, Network, Server, Shield } from "lucide-react";
import { useEffect, useState } from "react";
import { apiPath, fetchJson, fetchText } from "@/lib/http.ts";
import { useT } from "@/lib/i18n/instance.ts";
import type { GlobalData } from "@/lib/types.ts";

/** Minimal config shape the instance block reads from GET /api/v1/config. */
interface InstanceConfig {
  version: string;
  categories: string[];
  engines: Array<{ enabled: boolean }>;
  plugins: Array<{ enabled: boolean }>;
}

function useInstanceConfig(): { config: InstanceConfig | null; failed: boolean } {
  const [state, setState] = useState<{ config: InstanceConfig | null; failed: boolean }>({
    config: null,
    failed: false,
  });
  useEffect(() => {
    const controller = new AbortController();
    void fetchJson<InstanceConfig>(apiPath("/config"), {
      headers: { Accept: "application/json" },
      signal: controller.signal,
    })
      .then((config) => setState({ config, failed: false }))
      .catch(() => {
        /* quiet: the stats block collapses away instead of shimmering forever */
        setState((prev) => ({ config: prev.config, failed: true }));
      });
    return () => {
      controller.abort();
    };
  }, []);
  return state;
}

/** Fetches a license document and renders it verbatim; quiet when missing. */
function LicenseText({ url }: { url: string }) {
  const [text, setText] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    void fetchText(url, { signal: controller.signal })
      .then(setText)
      .catch(() => {
        /* quiet: the label row still renders */
      });
    return () => {
      controller.abort();
    };
  }, [url]);
  if (!text) {
    return null;
  }
  return (
    <pre className="mt-2 max-h-80 overflow-y-auto whitespace-pre-wrap break-words rounded-xl border border-line bg-surface p-3 font-mono text-xs leading-relaxed text-ink-2">
      {text}
    </pre>
  );
}

/** The theme's and the engine's licenses, full text side by side. */
export function LicenseContent() {
  return (
    <div className="space-y-4">
      <div>
        <p className="text-[13px] font-medium text-ink-2">
          ZJSearch <span className="font-normal text-ink-3">· Apache-2.0 with Commons Clause v1.0</span>
        </p>
        <LicenseText url="/static/themes/zjsearch/LICENSE.txt" />
      </div>
      <div>
        <p className="text-[13px] font-medium text-ink-2">
          SearXNG <span className="font-normal text-ink-3">· AGPL-3.0-or-later</span>
        </p>
        <LicenseText url="/static/themes/zjsearch/LICENSE-SearXNG.txt" />
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex flex-col bg-surface px-4 py-3.5 text-center">
      <div className="flex flex-1 items-center justify-center">
        <div className="text-xl font-semibold leading-7 tabular-nums text-ink">{value}</div>
      </div>
      <div className="mt-1 text-xs text-ink-3">{label}</div>
    </div>
  );
}

function StatPair({ label, enabled, disabled }: { label: string; enabled: number; disabled: number }) {
  const t = useT();
  return (
    <div className="flex flex-col bg-surface px-4 py-3.5 text-center">
      <div className="flex flex-1 flex-col items-center justify-center">
        <Tooltip content={t("instance_enabled")}>
          <span className="cursor-help text-xl font-semibold leading-7 tabular-nums text-ok">{enabled}</span>
        </Tooltip>
        <div aria-hidden="true" className="my-1 h-px w-8 bg-line" />
        <Tooltip content={t("instance_disabled")}>
          <span
            className={cn(
              "cursor-help text-base font-semibold leading-5 tabular-nums",
              disabled > 0 ? "text-warning" : "text-ink-3",
            )}
          >
            {disabled}
          </span>
        </Tooltip>
      </div>
      <div className="mt-1 text-xs text-ink-3">{label}</div>
    </div>
  );
}

/** Ghost twin of Stat — same cell padding and bar heights (text-xl = h-7,
    text-xs = h-4) so the loaded card swaps in without any height change. */
function StatSkeleton() {
  return (
    <div className="flex flex-col bg-surface px-4 py-3.5 text-center">
      <div className="flex flex-1 items-center justify-center">
        <div className="zjs-skeleton h-7 w-10" />
      </div>
      <div className="zjs-skeleton mx-auto mt-1 h-4 w-14" />
    </div>
  );
}

function StatPairSkeleton() {
  return (
    <div className="flex flex-col bg-surface px-4 py-3.5 text-center">
      <div className="flex flex-1 flex-col items-center justify-center">
        <div className="zjs-skeleton h-7 w-10" />
        <div className="my-1 h-px w-8 bg-line" />
        <div className="zjs-skeleton h-5 w-8" />
      </div>
      <div className="zjs-skeleton mx-auto mt-1 h-4 w-10" />
    </div>
  );
}

/** Live instance block: version, engines / categories / plugins counts and
    the configurable instance URLs (privacy policy, contact, public
    instances, settings custom links). */
export function InstancePage({ globals }: { globals: GlobalData }) {
  const t = useT();
  const { config, failed: configFailed } = useInstanceConfig();
  const links: Array<{ label: string; url: string; icon: LucideIcon }> = [];
  if (globals.donation_url) {
    links.push({ label: t("donate"), url: globals.donation_url, icon: Heart });
  }
  if (globals.git_url) {
    links.push({ label: t("source_code"), url: globals.git_url, icon: Code });
  }
  if (globals.docs_url) {
    links.push({ label: t("docs"), url: globals.docs_url, icon: BookOpen });
  }
  if (globals.issue_url) {
    links.push({ label: t("issue_tracker"), url: globals.issue_url, icon: Bug });
  }
  if (globals.privacypolicy_url) {
    links.push({ label: t("privacypolicy"), url: globals.privacypolicy_url, icon: Shield });
  }
  if (globals.contact_url) {
    links.push({ label: t("contact"), url: globals.contact_url, icon: Mail });
  }
  if (globals.public_instances_url) {
    links.push({ label: t("public_instances"), url: globals.public_instances_url, icon: Network });
  }
  for (const custom of globals.custom_links) {
    links.push({ label: custom.title, url: custom.url, icon: Link });
  }
  return (
    <article className="prose-basic animate-fade-up" dir="auto">
      <h1 className="flex items-center gap-2">
        <Server aria-hidden="true" className="size-5 shrink-0 text-accent" />
        {globals.instance_name}
      </h1>
      <p className="font-mono text-xs text-ink-3" dir="ltr">
        v{config?.version || globals.version}
      </p>
      {config ? (
        <div className="my-5 grid grid-cols-3 gap-px overflow-hidden rounded-card border border-line bg-line">
          <StatPair
            disabled={config.engines.filter((engine) => !engine.enabled).length}
            enabled={config.engines.filter((engine) => engine.enabled).length}
            label={t("engines")}
          />
          <StatPair
            disabled={config.plugins.filter((plugin) => !plugin.enabled).length}
            enabled={config.plugins.filter((plugin) => plugin.enabled).length}
            label={t("plugins")}
          />
          <Stat label={t("categories")} value={config.categories.length} />
        </div>
      ) : configFailed ? null : (
        <div
          aria-hidden="true"
          className="my-5 grid grid-cols-3 gap-px overflow-hidden rounded-card border border-line bg-line"
        >
          <StatPairSkeleton />
          <StatPairSkeleton />
          <StatSkeleton />
        </div>
      )}
      {links.length > 0 ? (
        <div className="divide-y divide-line overflow-hidden rounded-card border border-line">
          {links.map((link) => {
            const Icon = link.icon;
            return (
              <a
                className="flex items-center gap-3 px-4 py-3 text-sm text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink"
                href={link.url}
                key={link.url}
                rel="noreferrer"
                target="_blank"
              >
                <span className={cn(ICON_TILE_SOFT, "size-8 bg-surface-2 text-ink-3")}>
                  <Icon className="size-4" />
                </span>
                <span className="font-medium">{link.label}</span>
                <ExternalLink className="ms-auto size-3.5 shrink-0 text-ink-3" />
              </a>
            );
          })}
        </div>
      ) : null}
    </article>
  );
}
