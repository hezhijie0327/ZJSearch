// SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0

import { Button, DatePicker, Field, FormDialog, IconButton, Switch, TimePicker, toast } from "@hezhijie0327/zjdesign";
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { errorMessage } from "@/lib/http.ts";
import { useLocale, useT } from "@/lib/i18n/instance.ts";
import { createShare, listShares, revokeShare, type ShareRow, shareUrl } from "@/lib/shares.ts";

/** The thread page's share dialog (page-private): mint a public read-only
    link (`/s/<token>`) with an optional expiry -- default never, the API
    keys' own expiry contract -- and manage the thread's existing links
    (copy, revoke).  A live link serves the thread's CURRENT state, so the
    dialog never freezes content; it only hands out keys. */

function localDateValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function localTimeValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function formatShareExpiry(ms: number, locale: string): string {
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

export function ShareDialog({ onClose, open, threadId }: { onClose: () => void; open: boolean; threadId: string }) {
  const t = useT();
  const locale = useLocale();
  const [shares, setShares] = useState<ShareRow[]>([]);
  const [minted, setMinted] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [withExpiry, setWithExpiry] = useState(false);
  const [expireDate, setExpireDate] = useState("");
  const [expireTime, setExpireTime] = useState("");

  // the list loads on every open (a stale snapshot would lie about statuses)
  useEffect(() => {
    if (!open) {
      return;
    }
    let live = true;
    void listShares(threadId)
      .then((rows) => {
        if (live) {
          setShares(rows);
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
  }, [open, threadId]);

  const create = () => {
    let expiresAt: number | null = null;
    if (withExpiry) {
      const ms = new Date(`${expireDate}T${expireTime}`).getTime();
      if (!Number.isFinite(ms) || ms <= Date.now()) {
        toast(t("share_expires_invalid"), "danger");
        return;
      }
      expiresAt = ms;
    }
    setCreating(true);
    void createShare(threadId, expiresAt)
      .then((created) => {
        setMinted(shareUrl(created.token));
        setWithExpiry(false);
        setExpireDate("");
        setExpireTime("");
        return listShares(threadId).then(setShares);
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
    <FormDialog
      busy={creating}
      cancelLabel={t("close")}
      description={t("share_desc")}
      onCancel={onClose}
      onSubmit={create}
      open={open}
      submitLabel={t("share_create")}
      title={t("share_title")}
    >
      {minted ? (
        <div className="rounded-xl border border-accent/40 bg-accent/5 px-3 py-2.5">
          <p className="text-xs font-medium text-ink-3">{t("share_minted")}</p>
          <div className="mt-1 flex items-center gap-2">
            <code className="min-w-0 flex-1 truncate font-mono text-xs text-ink">{minted}</code>
            <Button
              className="rounded-lg px-2 py-1 text-xs font-medium text-accent hover:bg-accent/10"
              onClick={() => {
                void navigator.clipboard.writeText(minted);
              }}
              type="button"
              variant="bare"
            >
              {t("copy")}
            </Button>
          </div>
        </div>
      ) : null}
      <div className="flex items-center justify-between gap-3 rounded-xl border border-line px-3 py-2.5">
        <div>
          <p className="text-[13px] font-medium text-ink">{t("share_expires")}</p>
          {withExpiry ? null : <p className="mt-0.5 text-xs text-ink-3">{t("share_expires_never")}</p>}
        </div>
        <Switch checked={withExpiry} label={t("share_expires_set")} onChange={toggleExpiry} />
      </div>
      {withExpiry ? (
        <div className="grid grid-cols-2 items-start gap-3">
          <Field label={t("share_expires_date")}>
            <DatePicker
              label={t("share_expires_date")}
              min={localDateValue(new Date())}
              onValueChange={setExpireDate}
              value={expireDate}
            />
          </Field>
          <Field label={t("share_expires_time")}>
            <TimePicker label={t("share_expires_time")} onValueChange={setExpireTime} value={expireTime} />
          </Field>
        </div>
      ) : null}
      {shares.length > 0 ? (
        <ul className="space-y-2">
          {shares.map((row) => (
            <li
              className="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-2.5"
              key={row.id}
            >
              <div className="min-w-0">
                <p className="truncate font-mono text-xs text-ink">{shareUrl(row.token)}</p>
                <p className="mt-0.5 text-xs text-ink-3">
                  {row.status === "revoked" ? (
                    <span className="text-ink-3 line-through">{t("share_status_revoked")}</span>
                  ) : row.status === "expired" ? (
                    <span className="text-danger">{t("share_status_expired")}</span>
                  ) : row.expires == null ? (
                    t("share_expires_never")
                  ) : (
                    t("share_expires_at", { time: formatShareExpiry(row.expires, locale) })
                  )}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-1">
                {row.status === "active" ? (
                  <Button
                    aria-label={t("copy")}
                    className="rounded-lg px-2 py-1 text-xs font-medium text-accent hover:bg-accent/10"
                    onClick={() => {
                      void navigator.clipboard.writeText(shareUrl(row.token));
                    }}
                    type="button"
                    variant="bare"
                  >
                    {t("copy")}
                  </Button>
                ) : null}
                <IconButton
                  className="hover:bg-danger/10 hover:text-danger"
                  label={t("share_revoke")}
                  onClick={() => {
                    void revokeShare(row.id)
                      .then(() => listShares(threadId).then(setShares))
                      .catch((err: unknown) => {
                        toast(errorMessage(err), "danger");
                      });
                  }}
                  size="sm"
                >
                  <Trash2 aria-hidden="true" className="size-3.5" />
                </IconButton>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[13px] text-ink-3">{t("share_empty")}</p>
      )}
    </FormDialog>
  );
}
