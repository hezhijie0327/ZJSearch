// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The me drawer's ACCOUNT view, designed as one page: the identity
    banner (avatar round, display name, role badge, sign out), the
    storage section (the account list -- the owner's row expanded by
    default; the API keys (oidc), the model usage, and -- for admins --
    every account's tiles with the "clear account data" lever.
    Page-private to MePage -- nothing here exports beyond it. */

import {
  ConfirmDialog,
  EmptyState,
  Field,
  FormDialog,
  formatFilesize,
  formatTokens,
  Input,
  SettingsCard,
  StatTile,
} from "@hezhijie0327/zjdesign";
import type { LucideIcon } from "lucide-react";
import {
  ArrowDown,
  ArrowUp,
  AtSign,
  Brain,
  ChevronDown,
  Database,
  DatabaseZap,
  Gauge,
  KeyRound,
  LogOut,
  Plus,
  Trash2,
  TriangleAlert,
  UserRound,
} from "lucide-react";
import { useEffect, useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import { type EmbedUsageTotals, readEmbedUsage } from "@/lib/embed.ts";
import { useT } from "@/lib/i18n/instance.ts";
import {
  type AdminAccountUsage,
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

type StatsLens = Pick<
  KnowledgeStats,
  "threads" | "runs" | "answers" | "sources" | "documents" | "memories" | "events" | "approxBytes"
> & {
  usage?: KnowledgeStats["usage"];
};

function AdminHeader({ icon: Icon, title, badge }: { icon: LucideIcon; title: string; badge?: string }) {
  return (
    <div className="flex items-center justify-between">
      <div className="flex items-center gap-2">
        <Icon aria-hidden="true" className="size-4.5 text-ink-3" />
        <h2 className="text-sm font-semibold text-ink">{title}</h2>
      </div>
      {badge ? (
        <span className="rounded-full border border-line bg-surface px-2 py-0.5 text-xs text-ink-3">{badge}</span>
      ) : null}
    </div>
  );
}

/** The STORAGE tiles every account's footprint wears (the owner's own
    tiles and the admin's per-account tiles share the ONE anatomy).  The
    model's token spend is a different unit and a different question -- it
    rides `UsageStrip` below, separated by a rule. */
function StatsTiles({ stats, cols = 2 }: { stats: StatsLens; cols?: 2 | 4 }) {
  const t = useT();
  const rows: Array<{ label: string; value: string }> = [
    { label: t("me_stats_threads"), value: String(stats.threads) },
    { label: t("me_stats_runs"), value: String(stats.runs) },
    { label: t("me_stats_answers"), value: String(stats.answers) },
    { label: t("me_stats_sources"), value: String(stats.sources) },
    { label: t("me_stats_documents"), value: String(stats.documents) },
    { label: t("me_stats_memories"), value: String(stats.memories) },
    { label: t("me_stats_events"), value: String(stats.events) },
    { label: t("me_stats_size"), value: formatFilesize(stats.approxBytes) ?? "--" },
  ];
  return (
    <dl className={cols === 4 ? "grid grid-cols-2 gap-2 sm:grid-cols-4" : "grid grid-cols-2 gap-2"}>
      {rows.map((row) => (
        <StatTile key={row.label} label={row.label} value={row.value} />
      ))}
    </dl>
  );
}

export function AccountView({ onReset, stats }: { onReset: () => void; stats: KnowledgeStats | null }) {
  const t = useT();
  const [me, setMe] = useState<AuthMe | null>(null);
  const [meFailed, setMeFailed] = useState(false);
  const [logoutOpen, setLogoutOpen] = useState(false);
  const [embedUsage, setEmbedUsage] = useState<EmbedUsageTotals | undefined>(undefined);
  const [rerankUsage, setRerankUsage] = useState<RerankUsageTotals | undefined>(undefined);
  useEffect(() => {
    let live = true;
    void readMe()
      .then((identity) => {
        if (live) {
          setMe(identity);
        }
      })
      .catch(() => {
        if (live) {
          setMeFailed(true);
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
  const display = me?.display || me?.account || "";
  if (!me && !meFailed) {
    // the identity read is in flight: the account view's own boot ghost,
    // never a blank pane (the loading-is-a-shape contract)
    return <BootRowsCard rows={4} />;
  }
  if (meFailed) {
    return <EmptyState icon={<TriangleAlert />} line={t("save_failed")} title={t("no_data_available")} />;
  }
  return (
    <div className="space-y-5 animate-fade-in">
      {/* the identity banner */}
      {me ? (
        <SettingsCard>
          <div className="flex items-center gap-4 px-5 py-5 sm:px-6">
            <div
              aria-hidden="true"
              className="grid size-12 shrink-0 place-items-center rounded-full bg-accent-soft text-lg font-bold text-accent"
            >
              {(display || "?").trim().charAt(0).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex min-w-0 items-center gap-2">
                <p className="min-w-0 truncate text-[15px] font-semibold text-ink">
                  {display || t("me_account_anonymous")}
                </p>
                <span
                  className={
                    me.admin
                      ? "shrink-0 whitespace-nowrap rounded-full border border-accent/40 bg-accent-soft px-2 py-0.5 text-xs font-semibold text-accent"
                      : "shrink-0 whitespace-nowrap rounded-full border border-line px-2 py-0.5 text-xs text-ink-3"
                  }
                >
                  {me.admin ? t("me_role_admin") : t("me_role_user")}
                </span>
              </div>
              {me.mode === "oidc" ? (
                <p className="mt-0.5 flex items-center gap-1.5 truncate font-mono text-xs text-ink-3">
                  <AtSign aria-hidden="true" className="size-3 shrink-0" />
                  {me.account}
                </p>
              ) : null}
            </div>
            {me.mode === "oidc" ? (
              <button
                className="flex shrink-0 items-center gap-1.5 rounded-xl border border-line px-3 py-2 text-[13px] text-ink transition-colors hover:bg-surface-2"
                onClick={() => setLogoutOpen(true)}
                type="button"
              >
                <LogOut aria-hidden="true" className="size-3.5" />
                {t("me_logout")}
              </button>
            ) : null}
          </div>
        </SettingsCard>
      ) : null}

      {/* storage: the account list (the owner's row expanded by default) */}
      <SettingsCard>
        <div className="px-5 py-5 sm:px-6">
          <AdminHeader icon={Database} title={t("me_storage_title")} />
          {me ? (
            <div className="mt-3">
              <AccountStorageList me={me} onReset={onReset} stats={stats} />
            </div>
          ) : null}
        </div>
      </SettingsCard>

      <ApiKeysCard me={me} />

      {/* model usage */}
      {(() => {
        const embed = embedUsage?.calls ? embedUsage : undefined;
        const llm = stats?.usage;
        if (!llm && !embed) {
          return null;
        }
        const llmTiles = stats?.usage
          ? (
              [
                ["me_usage_input", stats.usage.input, ArrowUp],
                ["me_usage_output", stats.usage.output, ArrowDown],
                ["me_usage_thoughts", stats.usage.thoughts, Brain],
                ["me_usage_cached", stats.usage.cached, Database],
                ["me_usage_cache_write", stats.usage.cache_write, DatabaseZap],
              ] as Array<[Parameters<typeof t>[0], number | undefined, typeof ArrowUp]>
            ).filter(
              (entry): entry is [Parameters<typeof t>[0], number, typeof ArrowUp] =>
                typeof entry[1] === "number" && entry[1] !== 0,
            )
          : [];
        return (
          <SettingsCard>
            <div className="px-5 py-5 sm:px-6">
              <AdminHeader icon={Gauge} title={t("me_usage_title")} />
              {llmTiles.length > 0 ? (
                <>
                  <p className="mt-4 text-xs font-medium text-ink-3">{t("me_usage_group_llm")}</p>
                  <dl className="mt-2 grid grid-cols-[repeat(auto-fit,minmax(7.5rem,1fr))] gap-2">
                    {llmTiles.map(([label, value, Icon]) => (
                      <StatTile
                        icon={<Icon aria-hidden="true" className="size-3" />}
                        key={label}
                        label={t(label)}
                        mono
                        unit={t("me_usage_tokens")}
                        value={value.toLocaleString()}
                      />
                    ))}
                  </dl>
                </>
              ) : null}
              {embed || stats?.usage?.rerank || rerankUsage?.calls || stats?.usage?.decision ? (
                <div className="mt-4 grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-x-6 gap-y-4">
                  {embed ? (
                    <div>
                      <p className="text-xs font-medium text-ink-3">{t("me_usage_embedding")}</p>
                      <dl className="mt-2">
                        <StatTile
                          icon={<ArrowUp aria-hidden="true" className="size-3" />}
                          label={t("me_usage_input")}
                          mono
                          unit={t("me_usage_tokens")}
                          value={embed.input.toLocaleString()}
                        />
                      </dl>
                    </div>
                  ) : null}
                  {stats?.usage?.rerank || rerankUsage?.calls
                    ? (() => {
                        const rerankInput = (stats?.usage?.rerank?.tokens ?? 0) + (rerankUsage?.input ?? 0);
                        return (
                          <div>
                            <p className="text-xs font-medium text-ink-3">{t("me_usage_rerank")}</p>
                            <dl className="mt-2">
                              <StatTile
                                icon={<ArrowUp aria-hidden="true" className="size-3" />}
                                label={t("me_usage_input")}
                                mono
                                unit={t("me_usage_tokens")}
                                value={rerankInput.toLocaleString()}
                              />
                            </dl>
                          </div>
                        );
                      })()
                    : null}
                  {stats?.usage?.decision ? (
                    <div>
                      <p className="text-xs font-medium text-ink-3">{t("me_usage_decision")}</p>
                      <dl className="mt-2">
                        <StatTile
                          icon={<ArrowUp aria-hidden="true" className="size-3" />}
                          label={t("me_usage_input")}
                          mono
                          unit={t("me_usage_tokens")}
                          value={stats.usage.decision.tokens.toLocaleString()}
                        />
                      </dl>
                    </div>
                  ) : null}
                </div>
              ) : null}
              {llmTiles.length === 0 && !embed && !stats?.usage?.rerank && !stats?.usage?.decision ? (
                <p className="mt-4 text-[13px] text-ink-3">{t("me_usage_empty")}</p>
              ) : null}
            </div>
          </SettingsCard>
        );
      })()}

      {/* signing out ends the session: ask once, then hand over to the
          server's logout round trip */}
      <ConfirmDialog
        cancelLabel={t("ai_delete_cancel")}
        confirmLabel={t("me_logout")}
        message={t("me_logout_confirm")}
        onCancel={() => setLogoutOpen(false)}
        onConfirm={() => window.location.assign("/logout")}
        open={logoutOpen}
        title={t("me_logout")}
      />
    </div>
  );
}

/** The billing lens: the account's model spend, in TOKENS, on its own row
    under a rule -- a different unit from the storage tiles above, so it
    never reads as one more row of them.  Compact figures (`1100733` ->
    `1.1M`) with the exact count in the title. */
function UsageStrip({ usage }: { usage?: KnowledgeStats["usage"] }) {
  const t = useT();
  if (!usage || (!usage.input && !usage.output)) {
    return null;
  }
  const rows: Array<{ label: string; value: number; icon: typeof ArrowUp }> = [
    { label: t("me_usage_input"), value: usage.input ?? 0, icon: ArrowUp },
    { label: t("me_usage_output"), value: usage.output ?? 0, icon: ArrowDown },
  ];
  return (
    <div className="mt-3 border-t border-line pt-3">
      <p className="flex items-center gap-1.5 text-xs font-medium text-ink-3">
        <Gauge aria-hidden="true" className="size-3.5 shrink-0" />
        {t("me_usage_title")}
        <span className="font-normal">· {t("me_usage_tokens")}</span>
      </p>
      <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {rows.map((row) => {
          const Icon = row.icon;
          return (
            <StatTile
              icon={<Icon aria-hidden="true" className="size-3 shrink-0" />}
              key={row.label}
              label={row.label}
              mono
              title={row.value.toLocaleString()}
              unit={t("me_usage_tokens")}
              value={formatTokens(row.value)}
            />
          );
        })}
      </dl>
    </div>
  );
}

/** The account list behind the storage card: a regular user sees only
    their own row (expanded by default, the wipe is the self reset); an
    admin sees EVERY account -- self, members, the shared anonymous --
    each expandable, each wipeable through the admin lever. */
function AccountStorageList({ me, onReset, stats }: { me: AuthMe; onReset: () => void; stats: KnowledgeStats | null }) {
  const t = useT();
  const admin = me.admin && me.mode === "oidc";
  const [accounts, setAccounts] = useState<AdminAccountUsage[] | null>(null);
  const [wiping, setWiping] = useState<string | null>(null);
  const [wipeTarget, setWipeTarget] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(me.account);
  const reload = () => {
    void readAdminAccounts().then(setAccounts);
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: reload is a stable closure over setAccounts
  useEffect(() => {
    if (admin) {
      reload();
    }
  }, [admin]);
  type Row = { account: string; lens: StatsLens | AdminAccountUsage; isSelf: boolean };
  const zeroLens: StatsLens = {
    threads: 0,
    runs: 0,
    answers: 0,
    sources: 0,
    documents: 0,
    memories: 0,
    events: 0,
    approxBytes: 0,
  };
  const rows: Row[] = admin
    ? (() => {
        // the admin's OWN row stays in the list even with zero data --
        // the usage listing only knows accounts that already have rows
        const list: Row[] = (accounts ?? []).map((row) => ({
          account: row.account,
          lens: row,
          isSelf: row.account === me.account,
        }));
        if (!list.some((row) => row.isSelf)) {
          list.unshift({ account: me.account, lens: stats ?? zeroLens, isSelf: true });
        }
        return list;
      })()
    : [{ account: me.account, lens: stats ?? zeroLens, isSelf: true }];
  return (
    <div className="space-y-2">
      {rows.map((row) => {
        const isOpen = expanded === row.account;
        const name = row.isSelf ? me.display || me.account : row.account;
        return (
          <div className="rounded-xl border border-line" key={row.account}>
            <button
              className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-start transition-colors hover:bg-surface-2"
              onClick={() => {
                setExpanded(isOpen ? null : row.account);
              }}
              type="button"
            >
              <span className="flex min-w-0 items-center gap-2">
                <UserRound aria-hidden="true" className="size-3.5 shrink-0 text-ink-3" />
                <span className="truncate text-[13px] font-medium text-ink">{name}</span>
              </span>
              <span className="flex shrink-0 items-center gap-2 text-xs text-ink-3">
                {formatFilesize(row.lens.approxBytes) ?? "--"}
                <ChevronDown
                  aria-hidden="true"
                  className={`size-3.5 transition-transform ${isOpen ? "rotate-180" : ""}`}
                />
              </span>
            </button>
            {isOpen && (
              <div className="border-t border-line px-3 py-3">
                <StatsTiles cols={4} stats={row.lens} />
                <UsageStrip usage={row.lens.usage} />
                <div className="mt-3 flex justify-end">
                  <button
                    className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-danger transition-colors hover:bg-danger/5 disabled:opacity-50"
                    disabled={wiping !== null}
                    onClick={() => {
                      if (row.isSelf) {
                        onReset();
                        return;
                      }
                      setWipeTarget(row.account);
                    }}
                    type="button"
                  >
                    <Trash2 aria-hidden="true" className="size-3.5" />
                    {t("me_wipe")}
                  </button>
                </div>
              </div>
            )}
          </div>
        );
      })}
      {rows.length === 0 ? <p className="text-[13px] text-ink-3">{t("me_others_empty")}</p> : null}

      {/* the admin's account wipe asks through the family confirm dialog --
          never the browser's native confirm */}
      <ConfirmDialog
        cancelLabel={t("ai_delete_cancel")}
        confirmLabel={t("me_wipe")}
        message={wipeTarget ? t("me_wipe_confirm", { name: wipeTarget }) : ""}
        onCancel={() => setWipeTarget(null)}
        onConfirm={() => {
          const target = wipeTarget;
          setWipeTarget(null);
          if (!target) return;
          setWiping(target);
          void wipeAccount(target)
            .then(() => {
              reload();
              setExpanded(null);
            })
            .finally(() => setWiping(null));
        }}
        open={wipeTarget !== null}
        title={t("me_wipe")}
      />
    </div>
  );
}

function ApiKeysCard({ me }: { me: AuthMe | null }) {
  const t = useT();
  const [keys, setKeys] = useState<ApiKeyRow[]>([]);
  const [minted, setMinted] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [label, setLabel] = useState("");
  const [labelOpen, setLabelOpen] = useState(false);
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
    void createApiKey(label.trim() || t("me_keys_label_default"))
      .then((created) => {
        setMinted(created.key);
        setLabelOpen(false);
        setLabel("");
        return listApiKeys().then(setKeys);
      })
      .finally(() => setCreating(false));
  };
  return (
    <SettingsCard>
      <div className="px-5 py-5 sm:px-6">
        <AdminHeader badge={String(keys.length)} icon={KeyRound} title={t("me_keys_title")} />
        <p className="mt-2 text-[13px] leading-relaxed text-ink-3">{t("me_keys_desc")}</p>
        {minted ? (
          <div className="mt-3 rounded-xl border border-accent/40 bg-accent/5 px-3 py-2.5">
            <p className="text-xs font-medium text-ink-3">{t("me_keys_minted")}</p>
            <div className="mt-1 flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate font-mono text-xs text-ink">{minted}</code>
              <button
                className="rounded-lg px-2 py-1 text-xs font-medium text-accent hover:bg-accent/10"
                onClick={() => {
                  void navigator.clipboard.writeText(minted);
                }}
                type="button"
              >
                {t("me_keys_copy")}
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
                <p className="truncate text-[13px] text-ink">{row.label || t("me_keys_label_default")}</p>
                <p className="mt-0.5 text-xs text-ink-3">
                  {row.last_used ? t("me_keys_last_used") : t("me_keys_never_used")}
                </p>
              </div>
              <button
                aria-label={t("me_keys_revoke")}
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
          {keys.length === 0 ? <li className="text-[13px] text-ink-3">{t("me_keys_empty")}</li> : null}
        </ul>
        <button
          className="mt-3 flex w-full items-center justify-between rounded-xl border border-line px-4 py-3 text-start text-[13px] text-ink transition-colors hover:bg-surface-2 disabled:opacity-50"
          disabled={creating}
          onClick={() => setLabelOpen(true)}
          type="button"
        >
          {t("me_keys_create")}
          <Plus aria-hidden="true" className="size-3.5" />
        </button>
        <FormDialog
          busy={creating}
          cancelLabel={t("ai_delete_cancel")}
          description={t("me_keys_desc")}
          onCancel={() => setLabelOpen(false)}
          onSubmit={create}
          open={labelOpen}
          submitLabel={t("me_keys_create")}
          title={t("me_keys_create")}
        >
          <Field htmlFor="key-label" label={t("me_keys_label")}>
            <Input
              id="key-label"
              maxLength={120}
              onChange={(event) => setLabel(event.target.value)}
              placeholder={t("me_keys_label_placeholder")}
              value={label}
            />
          </Field>
        </FormDialog>
      </div>
    </SettingsCard>
  );
}
