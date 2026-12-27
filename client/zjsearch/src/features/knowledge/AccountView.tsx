// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

/** The me drawer's ACCOUNT view, designed as one page: the identity
    banner (avatar round, display name, role badge, sign out), the
    storage section (the account list -- the owner's row expanded by
    default; the API keys (oidc), the model usage, and -- for admins --
    every account's tiles with the "clear account data" lever.
    Page-private to MePage -- nothing here exports beyond it. */

import {
  ConfirmDialog,
  DatePicker,
  EmptyState,
  Field,
  FormDialog,
  formatFilesize,
  formatTokens,
  Input,
  SettingsCard,
  StatTile,
  Switch,
  TimePicker,
  toast,
} from "@hezhijie0327/zjdesign";
import { ICON_BTN } from "@hezhijie0327/zjdesign/styles";
import type { LucideIcon } from "lucide-react";
import {
  ArrowDown,
  ArrowUp,
  AtSign,
  Brain,
  Camera,
  ChevronDown,
  Database,
  DatabaseZap,
  Gauge,
  KeyRound,
  LogOut,
  Pencil,
  Plus,
  Trash2,
  TriangleAlert,
  UserRound,
} from "lucide-react";
import { type ChangeEvent, useEffect, useRef, useState } from "react";
import { BootRowsCard } from "@/components/BootGhosts.tsx";
import { errorMessage } from "@/lib/http.ts";
import { useLocale, useT } from "@/lib/i18n/instance.ts";
import {
  type AdminAccountUsage,
  type ApiKeyRow,
  type AuthMe,
  clearAvatar,
  createApiKey,
  listApiKeys,
  patchDisplay,
  readAdminAccounts,
  readMe,
  revokeApiKey,
  uploadAvatar,
  wipeAccount,
} from "@/lib/kb/keys.ts";
import type { KnowledgeStats, KnowledgeUsage } from "@/lib/kb/stats.ts";

/** The account's avatar: the resolved src's image, falling back to the
    initial-letter round.  The error state resets PER SRC (the family
    img hook seeds it once per mount -- a dead provider picture then
    permanently masked every later custom upload until the drawer
    remounted) and the img carries src as its key, so a re-upload's new
    ?v= swaps pixels immediately instead of showing the stale frame. */
function Avatar({ className, name, src }: { className: string; name: string; src: string }) {
  const [failed, setFailed] = useState(false);
  // reset the error state per src (React's adjusting-state-on-prop-change
  // pattern): a dead provider picture must not permanently mask every
  // later custom upload
  const [prevSrc, setPrevSrc] = useState(src);
  if (prevSrc !== src) {
    setPrevSrc(src);
    setFailed(false);
  }
  if (!src || failed) {
    return (
      <div
        aria-hidden="true"
        className={`grid shrink-0 place-items-center rounded-full bg-accent-soft font-bold text-accent ${className}`}
      >
        {(name || "?").trim().charAt(0).toUpperCase()}
      </div>
    );
  }
  return (
    <img
      alt=""
      className={`shrink-0 rounded-full object-cover ${className}`}
      key={src}
      onError={() => setFailed(true)}
      src={src}
    />
  );
}

type StatsLens = Pick<
  KnowledgeStats,
  "threads" | "runs" | "answers" | "sources" | "documents" | "memories" | "events" | "approxBytes"
> & {
  usage?: KnowledgeUsage | null;
};

const CROP_VIEW = 240;
/** The crop viewport's edge (css px) and the upload's edge -- the confirm
    canvas-cuts the visible square out of the image and resamples it here. */
const AVATAR_EDGE = 256;

/** The avatar CROP stage: the picked image panned inside a square
    viewport (pointer drag) and zoomed by the slider, viewport-center
    anchored.  Pure display -- the offsets/scale live in the owner, the
    confirm button (the dialog's submit) cuts the upload from them.
    Self-contained for now; a family AvatarCrop would generalize this. */
function CropStage({
  img,
  off,
  onDragMove,
  onZoom,
  scale,
  zoom,
}: {
  img: HTMLImageElement;
  off: { x: number; y: number };
  onDragMove: (off: { x: number; y: number }) => void;
  onZoom: (zoom: number) => void;
  scale: number;
  zoom: number;
}) {
  const [dragging, setDragging] = useState(false);
  const drag = useRef<{ px: number; py: number; off: { x: number; y: number } } | null>(null);
  return (
    <div>
      <div
        className="relative mx-auto touch-none select-none overflow-hidden rounded-field border border-line bg-surface-2"
        onPointerCancel={() => {
          drag.current = null;
          setDragging(false);
        }}
        onPointerDown={(event) => {
          event.preventDefault();
          event.currentTarget.setPointerCapture(event.pointerId);
          drag.current = { off, px: event.clientX, py: event.clientY };
          setDragging(true);
        }}
        onPointerMove={(event) => {
          const start = drag.current;
          if (!start) {
            return;
          }
          onDragMove({ x: start.off.x + event.clientX - start.px, y: start.off.y + event.clientY - start.py });
        }}
        onPointerUp={() => {
          drag.current = null;
          setDragging(false);
        }}
        style={{ cursor: dragging ? "grabbing" : "grab", height: CROP_VIEW, width: CROP_VIEW }}
      >
        <img
          alt=""
          draggable={false}
          src={img.src}
          style={{
            height: img.naturalHeight * scale,
            left: off.x,
            maxWidth: "none",
            pointerEvents: "none",
            position: "absolute",
            top: off.y,
            width: img.naturalWidth * scale,
          }}
        />
      </div>
      <input
        className="mt-3 w-full accent-[var(--accent)]"
        max={4}
        min={1}
        onChange={(event) => onZoom(Number.parseFloat(event.target.value))}
        step={0.01}
        type="range"
        value={zoom}
      />
    </div>
  );
}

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
    model's token spend rides the dedicated usage card below. */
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
  const [meError, setMeError] = useState("");
  const [logoutOpen, setLogoutOpen] = useState(false);
  const [nameOpen, setNameOpen] = useState(false);
  const [nameValue, setNameValue] = useState("");
  const [nameSaving, setNameSaving] = useState(false);
  const avatarInputRef = useRef<HTMLInputElement>(null);
  const [avatarBusy, setAvatarBusy] = useState(false);
  // the avatar CROP stage: the picked image decoded once, panned and
  // zoomed inside a square viewport -- the confirm canvas-cuts the 256px
  // upload out of the visible region, so the local preview IS the crop
  // (the user sees exactly the square they picked before any upload)
  const [crop, setCrop] = useState<{ img: HTMLImageElement; name: string; type: string; url: string } | null>(null);
  const [cropZoom, setCropZoom] = useState(1);
  const [cropOff, setCropOff] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const admin = Boolean(me?.admin && me.mode === "oidc");
  const [accounts, setAccounts] = useState<AdminAccountUsage[] | null>(null);
  useEffect(() => {
    let live = true;
    void readMe()
      .then((identity) => {
        if (live) {
          setMe(identity);
        }
      })
      .catch((err: unknown) => {
        if (live) {
          setMeError(errorMessage(err));
          setMeFailed(true);
        }
      });
    return () => {
      live = false;
    };
  }, []);
  useEffect(() => {
    if (!admin) {
      setAccounts(null);
      return;
    }
    let live = true;
    void readAdminAccounts()
      .then((rows) => {
        if (live) {
          setAccounts(rows);
        }
      })
      .catch((err: unknown) => {
        if (live) {
          setAccounts([]);
          toast(errorMessage(err), "danger");
        }
      });
    return () => {
      live = false;
    };
  }, [admin]);
  const reloadAccounts = () => {
    if (!admin) {
      return;
    }
    void readAdminAccounts()
      .then(setAccounts)
      .catch((err: unknown) => {
        setAccounts([]);
        toast(errorMessage(err), "danger");
      });
  };
  const display = me?.display || me?.account || "";
  // the display-name edit: save empty = clear -- the resolved display
  // reverts to the sign-in provider's data (the server answers the
  // updated identity document, so `me` swaps in place)
  const saveName = () => {
    setNameSaving(true);
    void patchDisplay(nameValue)
      .then((updated) => {
        setMe(updated);
        setNameOpen(false);
        toast(t("saved"), "ok");
      })
      .catch((err: unknown) => {
        toast(errorMessage(err), "danger");
      })
      .finally(() => setNameSaving(false));
  };
  // the avatar editor: upload swaps the custom leg in (the resolved url's
  // ?v= bumps, so every <img> refetches), remove drops it -- the resolved
  // avatar reverts to the provider's picture, then the letter round
  const applyAvatar = (op: Promise<AuthMe>, onDone?: () => void) => {
    setAvatarBusy(true);
    return op
      .then((updated) => {
        setMe(updated);
        onDone?.();
        toast(t("saved"), "ok");
      })
      .catch((err: unknown) => {
        toast(errorMessage(err), "danger");
      })
      .finally(() => setAvatarBusy(false));
  };
  const closeCrop = () => {
    setCrop((c) => {
      if (c) {
        URL.revokeObjectURL(c.url);
      }
      return null;
    });
    setCropZoom(1);
  };
  const onAvatarPick = (event: ChangeEvent<HTMLInputElement>) => {
    // reset FIRST so re-picking the same file re-fires onChange
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      // cover-center the image inside the square viewport to start
      const base = CROP_VIEW / Math.min(img.naturalWidth, img.naturalHeight);
      setCropZoom(1);
      setCropOff({
        x: (CROP_VIEW - img.naturalWidth * base) / 2,
        y: (CROP_VIEW - img.naturalHeight * base) / 2,
      });
      setCrop({ img, name: file.name || "avatar", type: file.type, url });
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      toast(t("me_avatar_invalid"), "danger");
    };
    img.src = url;
  };
  // the crop stage's zoom keeps the viewport's CENTER anchored, and the
  // offsets stay clamped so the square never shows canvas outside the image
  const cropScale = crop ? (CROP_VIEW / Math.min(crop.img.naturalWidth, crop.img.naturalHeight)) * cropZoom : 1;
  const clampCropOff = (off: { x: number; y: number }, scale: number) => {
    if (!crop) {
      return off;
    }
    return {
      x: Math.min(0, Math.max(CROP_VIEW - crop.img.naturalWidth * scale, off.x)),
      y: Math.min(0, Math.max(CROP_VIEW - crop.img.naturalHeight * scale, off.y)),
    };
  };
  const zoomCropTo = (zoom: number) => {
    if (!crop) {
      return;
    }
    const clamped = Math.min(4, Math.max(1, zoom));
    const s0 = cropScale;
    const s1 = (CROP_VIEW / Math.min(crop.img.naturalWidth, crop.img.naturalHeight)) * clamped;
    const cx = (CROP_VIEW / 2 - cropOff.x) / s0;
    const cy = (CROP_VIEW / 2 - cropOff.y) / s0;
    setCropZoom(clamped);
    setCropOff(clampCropOff({ x: CROP_VIEW / 2 - cx * s1, y: CROP_VIEW / 2 - cy * s1 }, s1));
  };
  const confirmCrop = () => {
    if (!crop) {
      return;
    }
    const side = CROP_VIEW / cropScale;
    const canvas = document.createElement("canvas");
    canvas.width = AVATAR_EDGE;
    canvas.height = AVATAR_EDGE;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      toast(t("save_failed"), "danger");
      return;
    }
    ctx.drawImage(crop.img, -cropOff.x / cropScale, -cropOff.y / cropScale, side, side, 0, 0, AVATAR_EDGE, AVATAR_EDGE);
    const png = crop.type === "image/png";
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          toast(t("save_failed"), "danger");
          return;
        }
        applyAvatar(uploadAvatar(blob, crop.name || "avatar"), closeCrop);
      },
      png ? "image/png" : "image/jpeg",
      0.9,
    );
  };
  if (!me && !meFailed) {
    // the identity read is in flight: the account view's own boot ghost,
    // never a blank pane (the loading-is-a-shape contract)
    return <BootRowsCard rows={4} />;
  }
  if (meFailed) {
    return <EmptyState icon={<TriangleAlert />} line={meError || t("save_failed")} title={t("no_data_available")} />;
  }
  return (
    <div className="space-y-5 animate-fade-in">
      {/* the identity banner */}
      {me ? (
        <SettingsCard>
          <div className="flex items-center gap-4 px-5 py-5 sm:px-6">
            <Avatar className="size-12 text-lg" name={display} src={me.avatar} />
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
                {me.mode === "oidc" ? (
                  <button
                    aria-label={t("me_display_edit")}
                    className={ICON_BTN}
                    onClick={() => {
                      setNameValue(me.custom);
                      setNameOpen(true);
                    }}
                    title={t("me_display_edit")}
                    type="button"
                  >
                    <Pencil aria-hidden="true" className="size-4" />
                  </button>
                ) : null}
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
              <AccountStorageList
                accounts={accounts}
                me={me}
                onAccountsChanged={reloadAccounts}
                onReset={onReset}
                stats={stats}
              />
            </div>
          ) : null}
        </div>
      </SettingsCard>

      <ApiKeysCard me={me} />

      {/* signing out ends the session: ask once, then hand over to the
          server's logout round trip */}
      <ConfirmDialog
        cancelLabel={t("ai_delete_cancel")}
        confirmLabel={t("me_logout")}
        message={t("me_logout_confirm")}
        onCancel={() => setLogoutOpen(false)}
        onConfirm={() => {
          // logout is POST-only (a GET would be CSRF-able by a link): a
          // hidden form posts it and the browser follows the redirect
          const form = document.createElement("form");
          form.action = "/logout";
          form.method = "POST";
          document.body.append(form);
          form.submit();
        }}
        open={logoutOpen}
        title={t("me_logout")}
      />

      {/* the profile edit: the avatar editor (upload swaps the custom
          leg in, remove drops it -- the resolved avatar reverts to the
          provider's picture) above the display-name field, whose input
          starts at the custom name (its placeholder shows the provider's
          data); an emptied save is the revert -- PATCH /me with "" drops
          the custom leg */}
      <FormDialog
        busy={crop ? avatarBusy : nameSaving}
        cancelLabel={t("ai_delete_cancel")}
        description={crop ? t("me_avatar_crop_hint") : t("me_display_desc")}
        onCancel={() => {
          closeCrop();
          setNameOpen(false);
        }}
        onSubmit={() => {
          if (crop) {
            confirmCrop();
            return;
          }
          saveName();
        }}
        open={nameOpen}
        submitLabel={crop ? t("me_avatar_use") : t("me_display_save")}
        title={crop ? t("me_avatar_crop") : t("me_display_edit")}
      >
        {crop ? (
          <CropStage
            img={crop.img}
            off={cropOff}
            onDragMove={(off) => {
              setCropOff(clampCropOff(off, cropScale));
            }}
            onZoom={zoomCropTo}
            scale={cropScale}
            zoom={cropZoom}
          />
        ) : (
          <>
            {me?.mode === "oidc" ? (
              <div className="mb-4 flex items-center gap-4">
                <Avatar className="size-14 text-xl" name={me?.display || ""} src={me?.avatar || ""} />
                <div className="min-w-0 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      className="flex items-center gap-1.5 rounded-xl border border-line px-3 py-1.5 text-[13px] text-ink transition-colors hover:bg-surface-2 disabled:opacity-50"
                      disabled={avatarBusy}
                      onClick={() => avatarInputRef.current?.click()}
                      type="button"
                    >
                      <Camera aria-hidden="true" className="size-3.5" />
                      {t("me_avatar_change")}
                    </button>
                    {me?.avatar_custom ? (
                      <button
                        className="rounded-xl px-2.5 py-1.5 text-[13px] font-medium text-danger transition-colors hover:bg-danger/5 disabled:opacity-50"
                        disabled={avatarBusy}
                        onClick={() => applyAvatar(clearAvatar())}
                        type="button"
                      >
                        {t("me_avatar_remove")}
                      </button>
                    ) : null}
                  </div>
                  <p className="text-xs text-ink-3">{t("me_avatar_hint")}</p>
                </div>
                <input accept="image/*" className="hidden" onChange={onAvatarPick} ref={avatarInputRef} type="file" />
              </div>
            ) : null}
            <Field htmlFor="display-name" label={t("me_display_label")}>
              <Input
                id="display-name"
                maxLength={60}
                onChange={(event) => setNameValue(event.target.value)}
                placeholder={me?.source || me?.account || ""}
                value={nameValue}
              />
            </Field>
          </>
        )}
      </FormDialog>
    </div>
  );
}

function UsageBreakdown({ usage }: { usage?: KnowledgeUsage | null }) {
  const t = useT();
  const llmTiles = usage
    ? (
        [
          ["me_usage_input", usage.input, ArrowUp],
          ["me_usage_output", usage.output, ArrowDown],
          ["me_usage_thoughts", usage.thoughts, Brain],
          ["me_usage_cached", usage.cached, Database],
          ["me_usage_cache_write", usage.cache_write, DatabaseZap],
        ] as Array<[Parameters<typeof t>[0], number | undefined, typeof ArrowUp]>
      ).filter(
        (entry): entry is [Parameters<typeof t>[0], number, typeof ArrowUp] =>
          typeof entry[1] === "number" && entry[1] !== 0,
      )
    : [];
  const embedTokens = usage?.embedding ? usage.embedding.tokens || usage.embedding.input || 0 : 0;
  const rerankTokens = usage?.rerank ? usage.rerank.tokens || usage.rerank.input || 0 : 0;
  const decisionTokens = usage?.decision ? usage.decision.tokens || usage.decision.input || 0 : 0;
  const side = [
    { key: "embedding", title: t("me_usage_embedding"), tokens: embedTokens },
    { key: "rerank", title: t("me_usage_rerank"), tokens: rerankTokens },
    { key: "decision", title: t("me_usage_decision"), tokens: decisionTokens },
  ].filter((item) => item.tokens > 0);
  if (llmTiles.length === 0 && side.length === 0) {
    return <p className="mt-4 text-[13px] text-ink-3">{t("me_usage_empty")}</p>;
  }
  return (
    <>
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
                title={`${value.toLocaleString()} ${t("me_usage_tokens")}`}
                unit={t("me_usage_tokens")}
                value={formatTokens(value)}
              />
            ))}
          </dl>
        </>
      ) : null}
      {side.length > 0 ? (
        <div className="mt-4 grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-x-6 gap-y-4">
          {side.map((item) => (
            <div key={item.key}>
              <p className="text-xs font-medium text-ink-3">{item.title}</p>
              <dl className="mt-2">
                <StatTile
                  icon={<ArrowUp aria-hidden="true" className="size-3" />}
                  label={t("me_usage_input")}
                  mono
                  title={`${item.tokens.toLocaleString()} ${t("me_usage_tokens")}`}
                  unit={t("me_usage_tokens")}
                  value={formatTokens(item.tokens)}
                />
              </dl>
            </div>
          ))}
        </div>
      ) : null}
    </>
  );
}

/** The account list behind the storage card: a regular user sees only
    their own row (expanded by default, the wipe is the self reset); an
    admin sees EVERY account -- self, members, the shared anonymous --
    each expandable, each wipeable through the admin lever. */
function AccountStorageList({
  accounts,
  me,
  onAccountsChanged,
  onReset,
  stats,
}: {
  accounts: AdminAccountUsage[] | null;
  me: AuthMe;
  onAccountsChanged: () => void;
  onReset: () => void;
  stats: KnowledgeStats | null;
}) {
  const t = useT();
  const admin = me.admin && me.mode === "oidc";
  const [wiping, setWiping] = useState<string | null>(null);
  const [wipeTarget, setWipeTarget] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(me.account);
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
                <div className="mt-3 border-t border-line pt-3">
                  <AdminHeader icon={Gauge} title={t("me_usage_title")} />
                  <UsageBreakdown usage={row.lens.usage} />
                </div>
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
              onAccountsChanged();
              setExpanded(null);
            })
            .catch((err: unknown) => {
              toast(errorMessage(err), "danger");
            })
            .finally(() => setWiping(null));
        }}
        open={wipeTarget !== null}
        title={t("me_wipe")}
      />
    </div>
  );
}

function localDateValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function localTimeValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function formatKeyExpiry(ms: number, locale: string): string {
  const date = new Date(ms);
  try {
    return new Intl.DateTimeFormat(locale, {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
  } catch {
    return date.toLocaleString();
  }
}

function ApiKeysCard({ me }: { me: AuthMe | null }) {
  const t = useT();
  const locale = useLocale();
  const [keys, setKeys] = useState<ApiKeyRow[]>([]);
  const [minted, setMinted] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [label, setLabel] = useState("");
  const [labelOpen, setLabelOpen] = useState(false);
  const [withExpiry, setWithExpiry] = useState(false);
  const [expireDate, setExpireDate] = useState("");
  const [expireTime, setExpireTime] = useState("");
  useEffect(() => {
    if (me?.mode !== "oidc") {
      return;
    }
    let live = true;
    void listApiKeys()
      .then((rows) => {
        if (live) {
          setKeys(rows);
        }
      })
      .catch((err: unknown) => {
        if (live) {
          toast(errorMessage(err), "danger");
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
    let expiresAt: number | null = null;
    if (withExpiry) {
      const ms = new Date(`${expireDate}T${expireTime}`).getTime();
      if (!Number.isFinite(ms) || ms <= Date.now()) {
        toast(t("me_keys_expires_invalid"), "danger");
        return;
      }
      expiresAt = ms;
    }
    setCreating(true);
    void createApiKey(label.trim() || t("me_keys_label_default"), expiresAt)
      .then((created) => {
        setMinted(created.key);
        setLabelOpen(false);
        setLabel("");
        setWithExpiry(false);
        setExpireDate("");
        setExpireTime("");
        return listApiKeys().then(setKeys);
      })
      .catch((err: unknown) => {
        toast(errorMessage(err), "danger");
      })
      .finally(() => setCreating(false));
  };
  const toggleExpiry = (on: boolean) => {
    setWithExpiry(on);
    if (on && !expireDate) {
      const initial = new Date(Date.now() + 86_400_000);
      setExpireDate(localDateValue(initial));
      setExpireTime(localTimeValue(initial));
    }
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
                  {" · "}
                  {row.expires_at == null ? (
                    t("me_keys_expires_never")
                  ) : row.expires_at <= Date.now() ? (
                    <span className="text-danger">
                      {t("me_keys_expired_at", { time: formatKeyExpiry(row.expires_at, locale) })}
                    </span>
                  ) : (
                    t("me_keys_expires_at", { time: formatKeyExpiry(row.expires_at, locale) })
                  )}
                </p>
              </div>
              <button
                aria-label={t("me_keys_revoke")}
                className="rounded-lg p-1.5 text-ink-3 hover:bg-danger/10 hover:text-danger"
                onClick={() => {
                  void revokeApiKey(row.id)
                    .then(() => listApiKeys().then(setKeys))
                    .catch((err: unknown) => {
                      toast(errorMessage(err), "danger");
                    });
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
          <div className="flex items-center justify-between gap-3 rounded-xl border border-line px-3 py-2.5">
            <div>
              <p className="text-[13px] font-medium text-ink">{t("me_keys_expires")}</p>
              {withExpiry ? null : <p className="mt-0.5 text-xs text-ink-3">{t("me_keys_expires_never")}</p>}
            </div>
            <Switch checked={withExpiry} label={t("me_keys_expires_set")} onChange={toggleExpiry} />
          </div>
          {withExpiry ? (
            <div className="grid grid-cols-2 items-start gap-3">
              <Field label={t("me_keys_expires_date")}>
                <DatePicker
                  label={t("me_keys_expires_date")}
                  min={localDateValue(new Date())}
                  onValueChange={setExpireDate}
                  value={expireDate}
                />
              </Field>
              <Field label={t("me_keys_expires_time")}>
                <TimePicker label={t("me_keys_expires_time")} onValueChange={setExpireTime} value={expireTime} />
              </Field>
            </div>
          ) : null}
        </FormDialog>
      </div>
    </SettingsCard>
  );
}
