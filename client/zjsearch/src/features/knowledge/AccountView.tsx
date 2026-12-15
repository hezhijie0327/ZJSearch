// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The knowledge page's sections: the thread rows (Vane's library list),
    the grouped search results, the memory surface (LobeHub's timeline +
    cards), the inspector reading pane (morphic), the admin drawer (the
    admin drawer) and the shared confirm dialog.
    Page-private to MePage -- nothing here exports beyond it
    EXCEPT the glyph identity map, which the drawer's views wear too. */

import { formatFilesize, SettingsCard } from "@hezhijie0327/zjdesign";
import type { LucideIcon } from "lucide-react";
import {
  ArrowDown,
  ArrowUp,
  Brain,
  Database,
  DatabaseZap,
  FileDown,
  Gauge,
  KeyRound,
  Plus,
  ShieldCheck,
  Trash2,
  Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import { type EmbedUsageTotals, readEmbedUsage } from "@/lib/embed.ts";
import { useT } from "@/lib/i18n/instance.ts";
import {
  type ApiKeyRow,
  type AuthMe,
  createApiKey,
  listApiKeys,
  readAdminAccounts,
  readMe,
  revokeApiKey,
  wipeAccount,
} from "@/lib/kb/keys.ts";
import type { KnowledgeStats } from "@/lib/kb/stats.ts";
import { type RerankUsageTotals, readRerankUsage } from "@/lib/rerank.ts";

/** The ONE glyph identity per knowledge surface: the segment tab, the kind
    directory's empty note and each view's own empty state wear the same
    icon -- one map, so they cannot drift apart again (the Layers-era
    empties once disagreed with every tab they lived under). */

function AdminHeader({ icon: Icon, title }: { icon: LucideIcon; title: string }) {
  return (
    <div className="flex items-center gap-2">
      <Icon aria-hidden="true" className="size-4.5 text-ink-3" />
      <h2 className="text-sm font-semibold text-ink">{title}</h2>
    </div>
  );
}

export function AccountView({
  onExport,
  onReset,
  stats,
}: {
  onExport: () => void;
  onReset: () => void;
  stats: KnowledgeStats | null;
}) {
  const t = useT();
  const [me, setMe] = useState<AuthMe | null>(null);
  const [embedUsage, setEmbedUsage] = useState<EmbedUsageTotals | undefined>(undefined);
  const [rerankUsage, setRerankUsage] = useState<RerankUsageTotals | undefined>(undefined);
  const [busy, setBusy] = useState<"export" | "import" | null>(null);
  useEffect(() => {
    let live = true;
    void readMe().then((identity) => {
      if (live) {
        setMe(identity);
      }
    });
    void readEmbedUsage().then((totals) => {
      if (live) {
        setEmbedUsage(totals);
      }
    });
    void readRerankUsage().then((totals) => {
      if (live) {
        setRerankUsage(totals);
      }
    });
    return () => {
      live = false;
    };
  }, []);
  const rows: Array<{ label: string; value: string }> = stats
    ? [
        { label: t("knowledge_admin_threads"), value: String(stats.threads) },
        { label: t("knowledge_admin_runs"), value: String(stats.runs) },
        { label: t("knowledge_admin_answers"), value: String(stats.answers) },
        { label: t("knowledge_admin_sources"), value: String(stats.sources) },
        { label: t("knowledge_admin_documents"), value: String(stats.documents) },
        { label: t("knowledge_admin_memories"), value: String(stats.memories) },
        { label: t("knowledge_admin_events"), value: String(stats.events) },
        { label: t("knowledge_admin_size"), value: formatFilesize(stats.approxBytes) ?? "--" },
      ]
    : [];
  return (
    <div className="space-y-6 animate-fade-in">
      {me ? (
        <SettingsCard>
          <div className="px-5 py-5 sm:px-6">
            <AdminHeader icon={ShieldCheck} title={t("knowledge_account_title")} />
            <dl className="mt-4 grid grid-cols-2 gap-2">
              <div className="rounded-xl border border-line bg-surface px-3 py-2.5">
                <dt className="text-xs text-ink-3">{t("knowledge_account_identity")}</dt>
                <dd className="mt-0.5 truncate text-sm font-medium text-ink">{me.display || me.account}</dd>
              </div>
              <div className="rounded-xl border border-line bg-surface px-3 py-2.5">
                <dt className="text-xs text-ink-3">{t("knowledge_account_role")}</dt>
                <dd className="mt-0.5 text-sm font-medium text-ink">
                  {me.admin ? t("knowledge_account_role_admin") : t("knowledge_account_role_user")}
                </dd>
              </div>
            </dl>
          </div>
        </SettingsCard>
      ) : null}
      {(() => {
        const embed = embedUsage?.calls ? embedUsage : undefined;
        const llm = stats?.usage;
        if (!llm && !embed) {
          return null;
        }
        // think only reports on SDKs that break reasoning out (openai's
        // reasoning_tokens; the anthropic protocol folds it into output
        // and reports nothing) -- a misleading 0 hides itself
        const llmTiles = stats?.usage
          ? (
              [
                ["knowledge_usage_input", stats.usage.input, ArrowUp],
                ["knowledge_usage_output", stats.usage.output, ArrowDown],
                ["knowledge_usage_thoughts", stats.usage.thoughts, Brain],
                ["knowledge_usage_cached", stats.usage.cached, Database],
                ["knowledge_usage_cache_write", stats.usage.cache_write, DatabaseZap],
              ] as Array<[Parameters<typeof t>[0], number | undefined, typeof ArrowUp]>
            ).filter(
              (entry): entry is [Parameters<typeof t>[0], number, typeof ArrowUp] =>
                typeof entry[1] === "number" && entry[1] !== 0,
            )
          : [];
        return (
          <SettingsCard>
            <div className="px-5 py-5 sm:px-6">
              <AdminHeader icon={Gauge} title={t("knowledge_admin_usage_title")} />
              {llmTiles.length > 0 ? (
                <>
                  <p className="mt-4 text-xs font-medium text-ink-3">{t("knowledge_usage_group_llm")}</p>
                  <dl className="mt-2 grid grid-cols-[repeat(auto-fit,minmax(7.5rem,1fr))] gap-2">
                    {llmTiles.map(([label, value, Icon]) => (
                      <div className="rounded-xl border border-line bg-surface px-3 py-2.5" key={label}>
                        <dt className="flex items-center gap-1 text-xs text-ink-3">
                          <Icon aria-hidden="true" className="size-3" />
                          {t(label)}
                        </dt>
                        <dd className="mt-0.5 font-mono text-sm font-medium text-ink">
                          {value.toLocaleString()}
                          <span className="ms-1 text-xs font-sans font-normal text-ink-3">
                            {t("knowledge_usage_tokens")}
                          </span>
                        </dd>
                      </div>
                    ))}
                  </dl>
                </>
              ) : null}
              {embed || stats?.usage?.rerank || rerankUsage?.calls || stats?.usage?.decision ? (
                // embed / rerank / decision: the LLM group's language -- one
                // group
                // title per model, ONE input tile inside (the score
                // endpoints are input-only); the three groups share ONE
                // row (they stack below sm).  The rerank tile sums BOTH
                // pools: the runs' cascade spend (run meta) AND the
                // browser recall's own calls (the usage:rerank row).
                <div className="mt-4 grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-x-6 gap-y-4">
                  {embed ? (
                    <div>
                      <p className="text-xs font-medium text-ink-3">{t("knowledge_usage_embedding")}</p>
                      <div className="mt-2 rounded-xl border border-line bg-surface px-3 py-2.5">
                        <dt className="flex items-center gap-1 text-xs text-ink-3">
                          <ArrowUp aria-hidden="true" className="size-3" />
                          {t("knowledge_usage_input")}
                        </dt>
                        <dd className="mt-0.5 font-mono text-sm font-medium text-ink">
                          {embed.input.toLocaleString()}
                          <span className="ms-1 text-xs font-sans font-normal text-ink-3">
                            {t("knowledge_usage_tokens")}
                          </span>
                        </dd>
                      </div>
                    </div>
                  ) : null}
                  {stats?.usage?.rerank || rerankUsage?.calls
                    ? (() => {
                        const rerankInput = (stats?.usage?.rerank?.tokens ?? 0) + (rerankUsage?.input ?? 0);
                        return (
                          <div>
                            <p className="text-xs font-medium text-ink-3">{t("knowledge_usage_rerank")}</p>
                            <div className="mt-2 rounded-xl border border-line bg-surface px-3 py-2.5">
                              <dt className="flex items-center gap-1 text-xs text-ink-3">
                                <ArrowUp aria-hidden="true" className="size-3" />
                                {t("knowledge_usage_input")}
                              </dt>
                              <dd className="mt-0.5 font-mono text-sm font-medium text-ink">
                                {rerankInput.toLocaleString()}
                                <span className="ms-1 text-xs font-sans font-normal text-ink-3">
                                  {t("knowledge_usage_tokens")}
                                </span>
                              </dd>
                            </div>
                          </div>
                        );
                      })()
                    : null}
                  {stats?.usage?.decision ? (
                    <div>
                      <p className="text-xs font-medium text-ink-3">{t("knowledge_usage_decision")}</p>
                      <div className="mt-2 rounded-xl border border-line bg-surface px-3 py-2.5">
                        <dt className="flex items-center gap-1 text-xs text-ink-3">
                          <ArrowUp aria-hidden="true" className="size-3" />
                          {t("knowledge_usage_input")}
                        </dt>
                        <dd className="mt-0.5 font-mono text-sm font-medium text-ink">
                          {stats.usage.decision.tokens.toLocaleString()}
                          <span className="ms-1 text-xs font-sans font-normal text-ink-3">
                            {t("knowledge_usage_tokens")}
                          </span>
                        </dd>
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}
              {llmTiles.length === 0 && !embed && !stats?.usage?.rerank && !stats?.usage?.decision ? (
                <p className="mt-4 text-[13px] text-ink-3">{t("knowledge_usage_empty")}</p>
              ) : null}
            </div>
          </SettingsCard>
        );
      })()}
      <ApiKeysCard me={me} />
      <SettingsCard>
        <div className="px-5 py-5 sm:px-6">
          <AdminHeader icon={Database} title={t("knowledge_admin_title")} />
          <dl className="mt-4 grid grid-cols-2 gap-2">
            {rows.map((row) => (
              <div className="rounded-xl border border-line bg-surface px-3 py-2.5" key={row.label}>
                <dt className="text-xs text-ink-3">{row.label}</dt>
                <dd className="mt-0.5 truncate text-sm font-medium text-ink">{row.value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="space-y-3 px-5 py-5 sm:px-6">
          {/* the snapshot pair: export downloads on the spot, import
              rides the file picker and the parent's confirm dialog */}
          <button
            className="flex w-full items-center justify-between rounded-xl border border-line px-4 py-3 text-start text-[13px] text-ink transition-colors hover:bg-surface-2 disabled:opacity-50"
            disabled={busy !== null}
            onClick={() => {
              setBusy("export");
              void Promise.resolve(onExport()).finally(() => setBusy(null));
            }}
            type="button"
          >
            {t("knowledge_admin_export")}
            <FileDown aria-hidden="true" className="size-3.5" />
          </button>
          <p className="text-xs leading-relaxed text-ink-3">{t("knowledge_admin_export_desc")}</p>
          <button
            className="flex w-full items-center justify-between rounded-xl border border-danger/40 px-4 py-3 text-start text-[13px] text-danger transition-colors hover:bg-danger/5"
            onClick={onReset}
            type="button"
          >
            {t("knowledge_admin_reset")}
            <Trash2 aria-hidden="true" className="size-3.5" />
          </button>
          <p className="text-xs leading-relaxed text-ink-3">{t("knowledge_admin_reset_desc")}</p>
        </div>
      </SettingsCard>
      {me?.admin ? <AdminStorageCard /> : null}
    </div>
  );
}

/** ADMIN: every account's storage footprint with the one-click wipe (the
    server's storage lever).  A plain window.confirm keeps this card
    self-contained (the shared confirm dialog is the page's). */
function AdminStorageCard() {
  const t = useT();
  const [accounts, setAccounts] = useState<
    Array<{
      account: string;
      threads: number;
      runs: number;
      items: number;
      memories: number;
      attachments: number;
      approxBytes: number;
    }>
  >([]);
  const [wiping, setWiping] = useState<string | null>(null);
  const reload = () => {
    void readAdminAccounts().then(setAccounts);
  };
  useEffect(reload, []);
  return (
    <SettingsCard>
      <div className="px-5 py-5 sm:px-6">
        <AdminHeader icon={Users} title={t("knowledge_admin_users_title")} />
        <p className="mt-2 text-xs leading-relaxed text-ink-3">{t("knowledge_admin_users_desc")}</p>
        <div className="mt-3 space-y-2">
          {accounts.map((row) => (
            <div
              className="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-2.5"
              key={row.account}
            >
              <div className="min-w-0">
                <p className="truncate text-[13px] font-medium text-ink">{row.account}</p>
                <p className="mt-0.5 text-xs text-ink-3">
                  {formatFilesize(row.approxBytes) ?? "--"} · {row.threads} {t("knowledge_admin_threads")} · {row.runs}{" "}
                  {t("knowledge_admin_runs")} · {row.items} {t("knowledge_admin_sources")} · {row.memories}{" "}
                  {t("knowledge_admin_memories")}
                </p>
              </div>
              <button
                aria-label={t("knowledge_admin_users_wipe")}
                className="rounded-lg p-1.5 text-ink-3 hover:bg-danger/10 hover:text-danger disabled:opacity-50"
                disabled={wiping !== null}
                onClick={() => {
                  if (!window.confirm(t("knowledge_admin_users_wipe_confirm", { name: row.account }))) {
                    return;
                  }
                  setWiping(row.account);
                  void wipeAccount(row.account)
                    .then(reload)
                    .finally(() => setWiping(null));
                }}
                type="button"
              >
                <Trash2 aria-hidden="true" className="size-3.5" />
              </button>
            </div>
          ))}
          {accounts.length === 0 ? <p className="text-[13px] text-ink-3">{t("knowledge_admin_users_empty")}</p> : null}
        </div>
      </div>
    </SettingsCard>
  );
}

/** The /api/v1 key-management card: visible ONLY in oidc auth mode (a
    key acts as its owning account's login -- anonymous deployments have
    one shared account, so there is nothing a key would own).  The
    plaintext shows exactly once at creation behind a copy button. */
function ApiKeysCard({ me }: { me: AuthMe | null }) {
  const t = useT();
  const [keys, setKeys] = useState<ApiKeyRow[]>([]);
  const [minted, setMinted] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  useEffect(() => {
    if (me?.mode !== "oidc") {
      return;
    }
    let live = true;
    void listApiKeys().then((rows) => {
      if (live) {
        setKeys(rows);
      }
    });
    return () => {
      live = false;
    };
  }, [me]);
  if (me?.mode !== "oidc") {
    return null;
  }
  const create = () => {
    setCreating(true);
    void createApiKey(t("knowledge_keys_label_default"))
      .then((created) => {
        setMinted(created.key);
        return listApiKeys().then(setKeys);
      })
      .finally(() => setCreating(false));
  };
  return (
    <SettingsCard>
      <div className="px-5 py-5 sm:px-6">
        <AdminHeader icon={KeyRound} title={t("knowledge_keys_title")} />
        <p className="mt-2 text-xs leading-relaxed text-ink-3">{t("knowledge_keys_desc")}</p>
        {minted ? (
          <div className="mt-3 rounded-xl border border-accent/40 bg-accent/5 px-3 py-2.5">
            <p className="text-xs font-medium text-ink-3">{t("knowledge_keys_minted")}</p>
            <div className="mt-1 flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate font-mono text-xs text-ink">{minted}</code>
              <button
                className="rounded-lg px-2 py-1 text-xs font-medium text-accent hover:bg-accent/10"
                onClick={() => {
                  void navigator.clipboard.writeText(minted);
                }}
                type="button"
              >
                {t("knowledge_keys_copy")}
              </button>
            </div>
          </div>
        ) : null}
        <ul className="mt-3 space-y-2">
          {keys.map((row) => (
            <li
              className="flex items-center justify-between rounded-xl border border-line bg-surface px-3 py-2.5"
              key={row.id}
            >
              <div className="min-w-0">
                <p className="truncate text-[13px] text-ink">{row.label || t("knowledge_keys_label_default")}</p>
                <p className="mt-0.5 text-xs text-ink-3">
                  {row.last_used ? t("knowledge_keys_last_used") : t("knowledge_keys_never_used")}
                </p>
              </div>
              <button
                aria-label={t("knowledge_keys_revoke")}
                className="rounded-lg p-1.5 text-ink-3 hover:bg-danger/10 hover:text-danger"
                onClick={() => {
                  void revokeApiKey(row.id).then(() => listApiKeys().then(setKeys));
                }}
                type="button"
              >
                <Trash2 aria-hidden="true" className="size-3.5" />
              </button>
            </li>
          ))}
          {keys.length === 0 ? <li className="text-[13px] text-ink-3">{t("knowledge_keys_empty")}</li> : null}
        </ul>
        <button
          className="mt-3 flex w-full items-center justify-between rounded-xl border border-line px-4 py-3 text-start text-[13px] text-ink transition-colors hover:bg-surface-2 disabled:opacity-50"
          disabled={creating}
          onClick={create}
          type="button"
        >
          {t("knowledge_keys_create")}
          <Plus aria-hidden="true" className="size-3.5" />
        </button>
      </div>
    </SettingsCard>
  );
}

// ------------------------------------------------------------------ shared

/** The one confirm dialog every destructive action funnels through (the
    knowledge drawer's old pattern).  ALWAYS-MOUNTED with an `open` flag:
    the dismissal plays its exit animation (useExitPresence) instead of
    snapping out of the DOM -- the one dialog in the panel that still
    unmounted instantly. */
