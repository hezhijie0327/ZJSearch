# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Context compaction for the research loop (the ``engine.run`` rounds).

Three tiers, cheapest first -- the port of ZCode's compact system onto
the canonical message list:

- **microcompact** (:func:`microcompact`): a pure-local pass that clears
  the BODIES of ``browse`` tool results (the
  fail-open page reads are the list's bulk), keeping the citation head
  of each so ``[n]`` identity survives.  No model call.
- **auto-compact** (:class:`Compactor.maybe_compact`): when the token
  estimate crosses the threshold, everything before the last round is
  summarized by ONE text-only completion and re-injected as a user
  message beside a MECHANICALLY rendered state block (the caller's
  ``compact_state`` callback -- findings ledger, task card, the source
  table) and the preserved last round.  The prefix (system + history +
  opener) is never touched: it is the cache-stable zone.
- **reactive** (:func:`looks_like_overflow`): a provider context-overflow
  rejection triggers one forced compaction and a turn retry.

Token counting prefers the PROVIDER's own number -- the last turn's
``usage.input`` IS the prompt size that turn actually billed -- and
falls back to a chars/3 estimate.  Config rides the ``zjsearch.compact``
settings block; the same reader runs inside every nested loop, so
subagent children inherit the policy automatically.  The compacted list
is just messages: ``ctx`` checkpoints, ``parse_resume`` and every dialect
projection need no changes.
"""

import copy
import logging
import threading
import time
import typing as t

from searx.zjsearch.ai.core.config import zj_block
from searx.zjsearch.ai.llm.streaming import LlmStream

logger = logging.getLogger(__name__)

MICROCOMPACT_TOOLS = frozenset({"browse"})
"""Tool results whose BODIES are clearable (the fail-open page reads --
the conversation's bulk).  ``search_web`` blocks stay: they are small
and carry the ``[n]`` identity lines."""

MICRO_KEEP_ROUNDS = 5
"""Round groups whose tool results stay verbatim (the most recent)."""

MICRO_MIN_BODY = 1_200
"""Tool results shorter than this never get cleared (not worth it)."""

MICRO_HEAD = 240
"""Chars of the citation head kept in a cleared result."""

AUTO_KEEP_ROUNDS = 1
"""The last assistant-started rounds preserved verbatim across an
auto-compact (the fresh reads the model is actively working from)."""

MIN_ROUNDS = 3
"""Summarizable rounds required before auto-compact fires (below this
there is nothing worth a summary call)."""

DEFAULT_CONTEXT_WINDOW = 200_000
"""The compaction window when the deployment does not name one."""

DEFAULT_THRESHOLD_RATIO = 0.8
"""The DSH-style pressure point as a fraction of the window: compaction
prepares once the estimate crosses this share.  Takes effect when
``zjsearch.compact.threshold_ratio`` is set; WITHOUT it the legacy
absolute margin applies (window - output reserve - buffer)."""

DEFAULT_RETAIN_RATIO = 0.16
"""The DSH-style verbatim-tail fraction: keep the newest rounds until
their combined estimate covers this share of the window (``retain_ratio``
/ ``retain_tokens`` refine ``keep_rounds`` -- more rounds survive when
the budget allows)."""

OUTPUT_RESERVE_TOKENS = 21_000
"""Reserved for the model's NEXT completion (input/output share the
provider window; compaction can only free the input side)."""

BUFFER_TOKENS = 13_000
"""Hysteresis below the effective window (the legacy absolute-margin
path)."""

CHARS_PER_TOKEN = 3
"""The cold-start estimator (provider usage is preferred whenever a
turn has completed)."""

IMAGE_ESTIMATE_TOKENS = 1_200
"""One image part's estimate (a data URL is invisible to chars/3 --
gemini bills ~256 tokens at medium resolution, claude ~1500; the middle
ground keeps image-heavy contexts honest against the threshold)."""

MIN_SAVINGS_TOKENS = 256
"""A microcompact pass that saves less is not committed."""

MAX_CONSECUTIVE_FAILURES = 3
"""The summary circuit breaker: after this many failed summary calls the
compactor stops trying (a broken gateway must not burn rounds).  The
LOCAL passes -- microcompact and the image offload -- stay available:
they need no model."""

DEFAULT_OVERFLOW_RETRIES = 3
"""The reactive compact-and-retry budget: how many overflow-triggered
passes one run may spend.  Pure defense -- every committed pass
strictly shrinks the context so the sequence converges anyway; three
leaves slack for estimate drift on very large contexts."""

SUMMARY_MAX_OUTPUT_TOKENS = 4_000
SUMMARY_FIRST_EVENT_TIMEOUT = 45.0
SUMMARY_TOTAL_TIMEOUT = 120.0

PRECOMPUTE_HEADROOM_TOKENS = 30_000
"""The auto summary starts in the BACKGROUND once the context climbs
into this much headroom below the threshold: the boundary that actually
crosses the threshold then applies a ready summary instead of stalling
on the call (the precompute had a whole round's head start).  A run
that settles before crossing loses one summary call's spend -- the
price of the head start, paid at most once per compaction epoch."""

PRECOMPUTE_JOIN_S = 20.0
"""How long the trigger boundary waits for an in-flight precompute
before falling back to the synchronous call (the worker keeps running
-- its result is simply no longer consumed)."""

SENTINEL = (
    "\n[... the rest of this older page text was cleared to keep the"
    " research context small; its key facts belong in your findings"
    " ledger and the source stays citable as above ...]"
)

IMAGE_PLACEHOLDER = (
    "[image removed from the working context to free tokens; the"
    " screenshot remains in the run's gallery -- re-open it with"
    " inspect_image if the pixels matter again]"
)

MECHANICAL_NOTE = (
    "The earlier rounds were dropped WITHOUT a summary (the summarizer"
    " was unavailable when the context overflowed).  The state block"
    " below is the authoritative record of the findings, sources and"
    " plan -- rebuild your working context from it and continue the"
    " research."
)

COMPACTION_PROMPT = """\
Summarize the research conversation above so work can continue in a
fresh context window.  Respond with TEXT ONLY -- do NOT call any tool.
A mechanical state block (active facts, open gaps, plan statuses and a
source-title table) is attached separately after your summary, so your
job is to preserve everything that block CANNOT carry.  Use exactly
these sections:

1. <direction> the user's exact question, the confirmed scope /
   <clarified> direction, EVERY <user_steering> instruction quoted
   VERBATIM (latest steers override older ones -- keep them all in
   order), deliverable/shape commitments, and any binding attachment
   conventions.
2. <evidence> the load-bearing facts and SPECIFICS that would otherwise
   be lost -- especially numbers (with units, currency, period/date and
   bases), exact specs, quotes, table cells and conditions read inside
   full page texts or computed by tools that were NOT written as ledger
   facts, each with its exact source [n] (or naming its deterministic
   tool for clock/calendar/calculate results, which owe no [n]).  Include
   facts already in the ledger too when their exact figures matter --
   precision here prevents re-reading pages later.  Never invent or
   estimate a number.
3. <sources_map> compact mapping for the [n] numbers you cite above:
   [n] -> short title / domain (and full URL for any non-obvious deep
   link you will need to reopen).
4. <tried> search queries, languages and categories ALREADY tried, plus
   dead ends (queries that returned ZERO results, bot-walled URLs that
   failed, filters that starved results, and which dupe keys are spent)
   so no round is wasted re-running them.  Include time-sensitive
   approvals already granted in the run (e.g. paid engine approval).
5. <delegations> EVERY subagent handle (S1, S2, ...), its assigned
   subtask and boundaries, its status (settled / background-running /
   awaiting follow-up), the key conclusions it contributed, and any
   queued or owed follow-up -- message_subtask needs these exact Sn ids,
   and a compaction must never make a live child look nonexistent.  Omit
   the section only when nothing was delegated.
6. <gaps> the open questions and unresolved source conflicts (with the
   [n] of the conflicting passages) that still need closing -- note
   which ones the plan/ledger already tracks.
7. <state> what was actively being worked on at the moment of cutoff and
   the exact immediate next step (including whether research was nearly
   done or still mid-gathering, and any time/round budget note received).
Keep it dense and under ~1200 words.  Never invent facts, handles or [n]
numbers, and write no tool calls."""

LENGTH_RESUME_NOTE = """\
Your previous reply hit the output token limit and was cut off mid-
thought.  Resume DIRECTLY from where it stopped -- no apology, no recap,
no re-stating what you already wrote.  If you are still in the research
phase, do NOT write long essays or write tool calls into prose: keep any
remaining note to one short sentence and emit the next tool calls
natively (batched in parallel) -- or stop calling tools if the work is
done.  If much remains, break it into smaller pieces."""

__all__ = [
    "Compactor",
    "LENGTH_RESUME_NOTE",
    "config_of",
    "estimate_messages",
    "looks_like_overflow",
    "microcompact",
    "offload_images",
    "split_rounds",
]

_OVERFLOW_PATTERNS = (
    "context length",
    "context_length",
    "context window",
    "context window exceeded",
    "prompt is too long",
    "prompt too long",
    "too many tokens",
    "maximum context",
    "max_input_tokens",
    "request too large",
    "exceeds the context",
    "exceeds the model",
    "input length exceeds",
    "reduce the length",
    "413",
)


def config_of(cfg: dict[str, t.Any] | None) -> dict[str, t.Any] | None:
    """The normalized compaction policy out of the ``zjsearch.compact``
    settings block (read directly -- ``cfg`` here is the ``llm`` block),
    with the DSH-style refinements: ratio-based thresholds
    (``threshold_ratio`` of the window), a verbatim-tail budget
    (``retain_ratio`` / ``retain_tokens`` refine ``keep_rounds``), a
    a bounded overflow-retry budget (``overflow_retries``, default 3
    -- pure defense: each committed pass strictly shrinks the context,
    so the retry sequence converges; the budget only caps a pathology),
    the summary output cap (``summary_max_tokens``), and per-model
    overrides
    (``model_policies``: exact model match first, then the longest
    name-prefix match -- a 1M-window gemini and a 128k local model get
    their own windows/ratios).  ``None`` when disabled.

    THE THRESHOLD AND THE TAIL ARE DERIVED when the deployment does not
    hand-tune them: the physical invariant ``threshold + max_tokens <=
    context_window`` (``max_tokens`` rides in from ``llm.params`` -- the
    cap every request actually sends) gives the pressure point, and the
    tail defaults to the window's 16% capped at half the threshold.  An
    explicit ``threshold_ratio`` / ``retain_ratio`` / ``retain_tokens``
    simply wins over the derivation.
    """
    raw = zj_block("compact")

    def _int(source: dict[str, t.Any], key: str, default: int) -> int:
        try:
            value = int(source.get(key, default))
        except (TypeError, ValueError):
            return default
        return value if value > 0 else default

    def _float(source: dict[str, t.Any], key: str, default: float) -> float:
        try:
            value = float(source.get(key, default))
        except (TypeError, ValueError):
            return default
        return value if 0 < value <= 1 else default

    enabled = raw.get("enabled")
    if enabled is None:
        enabled = True
    if not enabled:
        return None
    base = {
        "context_window": _int(raw, "context_window", DEFAULT_CONTEXT_WINDOW),
        "buffer_tokens": _int(raw, "buffer_tokens", BUFFER_TOKENS),
        "output_reserve": _int(raw, "output_reserve", OUTPUT_RESERVE_TOKENS),
        "threshold_ratio": _float(raw, "threshold_ratio", 0.0),
        "retain_ratio": _float(raw, "retain_ratio", DEFAULT_RETAIN_RATIO),
        "retain_tokens": _int(raw, "retain_tokens", 0),
        "keep_rounds": max(1, _int(raw, "keep_rounds", AUTO_KEEP_ROUNDS)),
        "micro_keep_rounds": max(1, _int(raw, "micro_keep_rounds", MICRO_KEEP_ROUNDS)),
        "min_savings_tokens": _int(raw, "min_savings_tokens", MIN_SAVINGS_TOKENS),
        "overflow_retries": max(1, _int(raw, "overflow_retries", DEFAULT_OVERFLOW_RETRIES)),
        "summary_max_tokens": _int(raw, "summary_max_tokens", SUMMARY_MAX_OUTPUT_TOKENS),
    }
    # the per-model overrides merge over the base (DSH's modelPolicies):
    # the EXACT model name first, then the longest name-prefix match --
    # one keyed row tunes the window/ratios of a whole model family
    model = str((cfg or {}).get("model") or "")
    override: dict[str, t.Any] = {}
    policies = raw.get("model_policies")
    if isinstance(policies, dict) and policies and model:
        if isinstance(policies.get(model), dict):
            override = policies[model]
        else:
            matches = [
                (len(name), spec)
                for name, spec in policies.items()
                if isinstance(spec, dict) and model.startswith(name)
            ]
            if matches:
                override = max(matches, key=lambda pair: pair[0])[1]
    for key, value in override.items():
        if key == "threshold_ratio" or key == "retain_ratio":
            coerced = _float({key: value}, key, base[key])
            base[key] = coerced
        else:
            base[key] = _int({key: value}, key, base[key])
    # THE OUTPUT CAP: the deployment's own completion cap first (the
    # ``params.max_tokens`` the transport actually sends -- YAML may
    # carry the underscored form "393_216"), then the explicit
    # ``output_reserve`` knob, then the historical default
    max_output = _max_tokens_of(cfg)
    if not max_output:
        max_output = _int(raw, "output_reserve", 0) or OUTPUT_RESERVE_TOKENS
    base["max_output"] = max_output
    # the threshold, three tiers: an explicit ``threshold_ratio`` wins
    # (it already encodes the reserve), else the PHYSICAL derivation
    # window - max_output - buffer (the invariant: at compaction time a
    # FULL max_tokens completion must still fit beside the prompt), and
    # a degenerate reserve (max_output swallows the window) falls back
    # to half the window with a warning
    if base["threshold_ratio"]:
        base["threshold"] = int(base["context_window"] * base["threshold_ratio"])
    else:
        threshold = base["context_window"] - min(max_output, base["context_window"]) - base["buffer_tokens"]
        if threshold < base["context_window"] // 4:
            logger.warning(
                "zjsearch compact: max_tokens %d leaves <%d%% of the %d window -- threshold floored to %d",
                max_output,
                int(100 * threshold / max(1, base["context_window"])),
                base["context_window"],
                base["context_window"] // 2,
            )
            threshold = base["context_window"] // 2
        base["threshold"] = max(0, threshold)
    # the verbatim-tail budget: retain_tokens (absolute) or an EXPLICIT
    # retain_ratio (top-level or per-model override) -- AUTO-DERIVED when
    # neither is configured, and capped at half the threshold so a small
    # window's tail can never swallow the summarizable span
    has_retain_ratio = "retain_ratio" in raw or "retain_ratio" in override
    if base["retain_tokens"]:
        base["retain_target"] = base["retain_tokens"]
    elif has_retain_ratio:
        base["retain_target"] = int(base["context_window"] * base["retain_ratio"])
    else:
        base["retain_target"] = min(
            int(base["context_window"] * DEFAULT_RETAIN_RATIO),
            max(1, base["threshold"] // 2),
        )
    return base


def _max_tokens_of(cfg: dict[str, t.Any] | None) -> int:
    """The transport's completion cap out of ``llm.params`` (the number
    every request actually sends) -- 0 when unset.  The params block is
    VERBATIM per dialect, and every SDK names the cap differently
    (audited against the installed SDKs): ``max_tokens`` on anthropic /
    dashscope (and openai chat's deprecated key), ``max_completion_tokens``
    on openai chat, ``max_output_tokens`` on openai responses AND
    google-genai -- all four shapes read, first present wins.  The
    underscored YAML form ("393_216") resolves like the plain one."""
    params = (cfg or {}).get("params")
    if not isinstance(params, dict):
        return 0
    for key in ("max_tokens", "max_completion_tokens", "max_output_tokens"):
        raw = params.get(key)
        if raw is None:
            continue
        try:
            value = int(str(raw).replace("_", ""))
        except (TypeError, ValueError):
            continue
        if value > 0:
            return value
    return 0


def estimate_tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN


def estimate_messages(messages: list[dict[str, t.Any]]) -> int:
    """The cold-start estimate: visible content + tool-call arguments +
    image parts (a flat per-image token estimate -- a data URL is
    invisible to chars/3), all folded into the chars accumulator
    (reasoning echoes included -- they ride the prompt too)."""
    total = 0
    for message in messages:
        content = message.get("content")
        if isinstance(content, str):
            total += len(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict):
                    if part.get("type") == "image_url":
                        total += IMAGE_ESTIMATE_TOKENS * CHARS_PER_TOKEN
                    else:
                        total += len(str(part.get("text") or ""))
        for call in message.get("tool_calls") or []:
            args = call.get("function") or {}
            total += len(str(args.get("arguments") or ""))
        for block in message.get("reasoning_blocks") or []:
            total += len(str((block or {}).get("text") or ""))
    return total // CHARS_PER_TOKEN


def split_rounds(
    messages: list[dict[str, t.Any]],
) -> tuple[list[dict[str, t.Any]], list[list[dict[str, t.Any]]]]:
    """The conversation as (prefix, round groups): a group starts at an
    assistant message that carries tool_calls (plain assistant turns --
    history echoes, the length-continuation stub -- belong to the flow
    they sit in); everything before the first one is the prefix."""
    first = None
    for index, message in enumerate(messages):
        if message.get("role") == "assistant" and message.get("tool_calls"):
            first = index
            break
    if first is None:
        return list(messages), []
    prefix = list(messages[:first])
    groups: list[list[dict[str, t.Any]]] = []
    for message in messages[first:]:
        if message.get("role") == "assistant" and message.get("tool_calls"):
            groups.append([message])
        elif groups:
            groups[-1].append(message)
    return prefix, groups


def microcompact(
    messages: list[dict[str, t.Any]],
    *,
    keep_rounds: int = MICRO_KEEP_ROUNDS,
    min_savings_tokens: int = MIN_SAVINGS_TOKENS,
) -> list[dict[str, t.Any]] | None:
    """The local clearing pass -- returns a NEW list when the savings are
    worth it, else ``None`` (copy-on-write; the input list is never
    mutated).  Idempotent via the sentinel marker."""
    prefix, groups = split_rounds(messages)
    if len(groups) <= keep_rounds:
        return None
    old_count = len(groups) - keep_rounds
    changed = False
    savings = 0
    rebuilt: list[dict[str, t.Any]] = list(prefix)
    for index, group in enumerate(groups):
        if index >= old_count:
            rebuilt.extend(group)
            continue
        for message in group:
            content = message.get("content")
            if (
                message.get("role") == "tool"
                and str(message.get("name") or "") in MICROCOMPACT_TOOLS
                and isinstance(content, str)
                and len(content) > MICRO_MIN_BODY
                and SENTINEL not in content
            ):
                head = content[:MICRO_HEAD]
                cut = head.rfind("\n")
                if cut > 80:
                    head = head[:cut]
                savings += len(content) - len(head) - len(SENTINEL)
                rebuilt.append({**message, "content": head + SENTINEL})
                changed = True
            else:
                rebuilt.append(message)
    if not changed or savings // CHARS_PER_TOKEN < min_savings_tokens:
        return None
    return rebuilt


def offload_images(
    messages: list[dict[str, t.Any]],
    *,
    keep_rounds: int = MICRO_KEEP_ROUNDS,
    min_savings_tokens: int = MIN_SAVINGS_TOKENS,
) -> list[dict[str, t.Any]] | None:
    """The image-offload pass (the dsh-compaction-image-offload port):
    old rounds' image parts (the inspect_image screenshots -- data URLs
    the char estimator cannot even see) get their pixels dropped for a
    text placeholder; the most recent ``keep_rounds`` groups' images
    stay verbatim (the model is actively working from them).  Copy-on-
    write like :func:`microcompact`; commits only when the freed token
    estimate clears ``min_savings_tokens``.  The prefix is untouched
    (cache-stable zone)."""
    prefix, groups = split_rounds(messages)
    if len(groups) <= keep_rounds:
        return None
    old_count = len(groups) - keep_rounds
    savings = 0
    rebuilt: list[dict[str, t.Any]] = list(prefix)
    for index, group in enumerate(groups):
        if index >= old_count:
            rebuilt.extend(group)
            continue
        for message in group:
            content = message.get("content")
            if isinstance(content, list) and any(
                isinstance(part, dict) and part.get("type") == "image_url" for part in content
            ):
                parts: list[t.Any] = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "image_url":
                        savings += IMAGE_ESTIMATE_TOKENS
                        parts.append({"type": "text", "text": IMAGE_PLACEHOLDER})
                    else:
                        parts.append(part)
                rebuilt.append({**message, "content": parts})
            else:
                rebuilt.append(message)
    if not savings or savings < min_savings_tokens:
        return None
    return rebuilt


def looks_like_overflow(error_text: str) -> bool:
    """Whether a provider failure reads as a context-overflow rejection
    (the reactive compact's trigger)."""
    lowered = str(error_text or "").lower()
    return bool(lowered) and any(pattern in lowered for pattern in _OVERFLOW_PATTERNS)


class Compactor:
    """One loop's compaction state machine: observes each turn's provider
    usage, and at the round boundary decides micro / auto / (forced)
    compaction.  ``compact_state`` renders the AUTHORITATIVE state block
    (findings ledger, task card, source table) that rides every summary
    injection -- the summary model's prose is support, never the record.
    ``tally`` folds the summary call's spend into the run's account."""

    def __init__(
        self,
        cfg: dict[str, t.Any],
        compact_state: t.Callable[[], str] | None = None,
        tally: t.Any = None,
    ) -> None:
        self.cfg = cfg or {}
        self.state_block = compact_state
        self.tally = tally
        policy = config_of(cfg)
        self.enabled = policy is not None
        policy = policy or {}
        self.context_window = policy.get("context_window", DEFAULT_CONTEXT_WINDOW)
        self.threshold = policy.get("threshold", self.context_window)
        self.retain_target = policy.get("retain_target", 0)
        self.keep_rounds = policy.get("keep_rounds", AUTO_KEEP_ROUNDS)
        self.micro_keep_rounds = policy.get("micro_keep_rounds", MICRO_KEEP_ROUNDS)
        self.min_savings_tokens = policy.get("min_savings_tokens", MIN_SAVINGS_TOKENS)
        self.summary_max_tokens = policy.get("summary_max_tokens", SUMMARY_MAX_OUTPUT_TOKENS)
        # the overflow-retry budget: how many reactive compact-and-retry
        # passes one run may spend (pure defense -- the passes strictly
        # shrink the context, so the sequence converges anyway)
        self.overflow_retries = policy.get("overflow_retries", DEFAULT_OVERFLOW_RETRIES)
        self.overflow_used = 0
        self.last_input_tokens = 0
        self.consecutive_failures = 0
        self.summary_lock = threading.Lock()
        # THE BACKGROUND PRECOMPUTE (at most one): the summary over a
        # private snapshot, started when the context climbs into the
        # headroom below the threshold.  Only the driver thread touches
        # the slot; the worker publishes its result under the pre's own
        # lock (the tally fold rides the DRIVER at harvest -- never on
        # the worker).
        self._precompute: "_Precompute | None" = None

    # -- observation -------------------------------------------------

    def observe(self, meta: dict[str, t.Any] | None) -> None:
        """Record the turn's provider prompt size (the exact number the
        provider billed for THIS conversation as of that request)."""
        usage = (meta or {}).get("usage") or {}
        try:
            self.last_input_tokens = max(self.last_input_tokens, int(usage.get("input") or 0))
        except (TypeError, ValueError):
            pass

    def _size_estimate(self, messages: list[dict[str, t.Any]]) -> int:
        return max(self.last_input_tokens, estimate_messages(messages))

    # -- the background precompute -------------------------------------

    def _maybe_start_precompute(self, messages: list[dict[str, t.Any]], size: int) -> None:
        """Start the background summary when the context climbs into the
        headroom below the threshold.  ONE per epoch: the slot stays
        taken until a boundary harvests it, so a size hovering in the
        band never re-spends the summary call (the coverage gate judges
        the result at the trigger, not the start)."""
        if self._precompute is not None:
            return
        if size >= self.threshold or size < self.threshold - PRECOMPUTE_HEADROOM_TOKENS:
            return
        if self.consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            return
        _prefix, groups = split_rounds(messages)
        if len(groups) < MIN_ROUNDS:
            return
        pre = _Precompute(groups_covered=len(groups))
        pre.thread = threading.Thread(
            target=self._precompute_worker,
            args=(copy.deepcopy(messages), pre),
            daemon=True,
            name="zjs-compact-precompute",
        )
        self._precompute = pre
        pre.thread.start()
        logger.info(
            "zjsearch compact: precompute started in the background (%s rounds, %s est. tokens)",
            len(groups),
            size,
        )

    def _precompute_worker(self, snapshot: list[dict[str, t.Any]], pre: "_Precompute") -> None:
        """The background summary over the private snapshot.  Fails open
        (an unusable result simply never gets consumed); the spend rides
        the run's tally at harvest, on the driver thread."""
        try:
            cfg, request = self._summary_request(snapshot)
            summary, meta = _complete_text(cfg, request)
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning(
                "zjsearch compact: precompute summary failed: %s: %s",
                type(exc).__name__,
                str(exc)[:200],
            )
            summary, meta = "", None
        ok = bool(summary.strip())
        with self.summary_lock:
            self.consecutive_failures = 0 if ok else self.consecutive_failures + 1
        with pre.lock:
            pre.summary = summary if ok else None
            pre.meta = meta
            pre.done = True

    def _precomputed_summary(self, groups_needed: int) -> str | None:
        """Harvest the precompute at the trigger boundary: a ready result
        that covers every round about to be dropped applies WITHOUT a
        model call; anything else (not ready after the bounded join,
        failed, stale) returns ``None`` and the synchronous pass runs."""
        pre = self._precompute
        if pre is None:
            return None
        self._precompute = None  # consumed either way
        if pre.thread.is_alive():
            pre.thread.join(timeout=PRECOMPUTE_JOIN_S)
        with pre.lock:
            summary, meta = pre.summary, pre.meta
        if not summary:
            return None
        if pre.groups_covered < groups_needed:
            logger.info(
                "zjsearch compact: precompute is stale (%s rounds covered, %s needed) -- synchronous pass",
                pre.groups_covered,
                groups_needed,
            )
            return None
        if meta and self.tally is not None:
            try:
                self.tally.absorb(meta)
            except Exception:  # pylint: disable=broad-except
                pass
        logger.info(
            "zjsearch compact: precomputed summary applied (%s rounds covered, no model call)",
            pre.groups_covered,
        )
        return summary

    # -- the round-boundary hook ---------------------------------------

    def maybe_compact(
        self,
        messages: list[dict[str, t.Any]],
        *,
        next_round: int = 0,
        force: bool = False,
    ) -> t.Iterator[dict[str, t.Any]]:
        """The loop's top-of-round yield: the LOCAL passes first (the
        image offload, then microcompact -- both free, both available
        regardless of the summary breaker), then the auto summary when
        the size still sits at/above the threshold (``force`` skips the
        threshold -- the reactive path).  When the forced summary is
        unavailable (the breaker, an empty summary) the MECHANICAL
        emergency takes over: drop every round but the last and let the
        state block carry the record -- a dying run never dies for lack
        of a summarizer.  MUTATES ``messages`` in place on a committed
        compaction; yields ``compact`` wire events."""
        if not self.enabled:
            return
        # the image offload: old screenshots' pixels leave the context
        offloaded = offload_images(
            messages,
            keep_rounds=self.micro_keep_rounds,
            min_savings_tokens=self.min_savings_tokens,
        )
        if offloaded is not None:
            pre = self._size_estimate(messages)
            messages[:] = offloaded
            post = self._size_estimate(messages)
            logger.info(
                "zjsearch compact: image offload cleared old screenshots (%s -> %s est. tokens)",
                pre,
                post,
            )
            yield {
                "e": "compact",
                "round": next_round,
                "trigger": "micro",
                "pre": pre,
                "post": post,
                "summarized": 0,
                "kept": 0,
            }
        # microcompact: the free first line of defense
        cleared = microcompact(
            messages,
            keep_rounds=self.micro_keep_rounds,
            min_savings_tokens=self.min_savings_tokens,
        )
        if cleared is not None:
            pre = self._size_estimate(messages)
            messages[:] = cleared
            post = self._size_estimate(messages)
            logger.info(
                "zjsearch compact: microcompact cleared old page reads (%s -> %s est. tokens)",
                pre,
                post,
            )
            yield {
                "e": "compact",
                "round": next_round,
                "trigger": "micro",
                "pre": pre,
                "post": post,
                "summarized": 0,
                "kept": 0,
            }
        # auto-compact: the summary pass
        size = self._size_estimate(messages)
        if not force and size < self.threshold:
            self._maybe_start_precompute(messages, size)
            return
        prefix, groups = split_rounds(messages)
        min_groups = 2 if force else MIN_ROUNDS
        if len(groups) < min_groups:
            return
        kept = self._retained(groups)
        # a ready background precompute applies without a model call;
        # otherwise the synchronous call (the breaker gates both)
        summary = self._precomputed_summary(len(groups) - len(kept))
        if summary is None and self.consecutive_failures < MAX_CONSECUTIVE_FAILURES:
            summary = self._run_summary(messages, force=force)
        if summary is None:
            if not force:
                return
            # THE MECHANICAL EMERGENCY: the summarizer is unavailable
            # (breaker tripped, empty summary) -- a dying run still gets
            # its context freed, deterministically: every round but the
            # last leaves, the state block is the record (LobeHub's
            # compact-and-retry resilience without the user in the loop)
            kept = groups[-self.keep_rounds :] or groups[-1:]
            summarized_count = len(groups) - len(kept)
            pre = self._size_estimate(messages)
            messages[:] = [
                *prefix,
                self._summary_message(MECHANICAL_NOTE),
                *[m for group in kept for m in group],
            ]
            self.last_input_tokens = estimate_messages(messages)
            logger.warning(
                "zjsearch compact: MECHANICAL emergency compaction %s -> %s est. tokens"
                " (%s rounds dropped, no summary available)",
                pre,
                self.last_input_tokens,
                summarized_count,
            )
            yield {
                "e": "compact",
                "round": next_round,
                "trigger": "reactive",
                "pre": pre,
                "post": self.last_input_tokens,
                "summarized": 0,
                "kept": len(kept),
            }
            return
        summarized_count = len(groups) - len(kept)
        pre = size
        messages[:] = [
            *prefix,
            self._summary_message(summary),
            *[m for group in kept for m in group],
        ]
        self.last_input_tokens = estimate_messages(messages)
        logger.info(
            "zjsearch compact: auto-compact %s -> %s est. tokens (%s rounds summarized, %s kept)",
            pre,
            self.last_input_tokens,
            summarized_count,
            len(kept),
        )
        yield {
            "e": "compact",
            "round": next_round,
            "trigger": "reactive" if force else "auto",
            "pre": pre,
            "post": self.last_input_tokens,
            "summarized": summarized_count,
            "kept": len(kept),
            # the generated digest itself rides the event so the timeline
            # can show what the summary said (same cap as the message)
            "summary": summary.strip()[:12_000],
        }

    # -- the summary call ----------------------------------------------

    def _summary_message(self, summary_text: str) -> dict[str, t.Any]:
        parts = [
            "<compacted_context>",
            "The research conversation was compacted: earlier rounds were"
            " summarized below to keep the context small.  Everything after"
            " this message is recent, verbatim history.",
            "<summary>",
            summary_text.strip()[:12_000],
            "</summary>",
        ]
        if self.state_block is not None:
            try:
                block = self.state_block()
            except Exception as exc:  # pylint: disable=broad-except
                logger.warning("zjsearch compact: state block failed: %s", exc)
                block = ""
            if block:
                parts.append(block)
        parts.append(
            "Continue the research from where it left off within your tier's"
            " <depth> policy: do NOT re-run searches or page reads whose"
            " results the summary or state block already records (their [n]"
            " citations stay valid, and the duplicate guard remembers them)."
            " Re-sync your ledger via record_findings and plan via update_plan"
            " only where results above are not yet recorded, riding those"
            " calls in parallel with new gathering calls."
        )
        parts.append("</compacted_context>")
        return {"role": "user", "content": "\n".join(parts)}

    def _retained(self, groups: list[list[dict[str, t.Any]]]) -> list[list[dict[str, t.Any]]]:
        """The commit's verbatim tail: the last ``keep_rounds`` groups,
        extended backward toward the configured share of the window
        (DSH's retainTokens).  Shared with the precompute's coverage
        gate, so both sides agree on exactly which rounds survive."""
        kept = groups[-self.keep_rounds :]
        if self.retain_target:
            retained_estimate = sum(estimate_messages(group) for group in kept)
            index = len(groups) - len(kept) - 1
            while index >= 0 and retained_estimate < self.retain_target:
                kept.insert(0, groups[index])
                retained_estimate += estimate_messages(groups[index])
                index -= 1
        return kept

    def _summary_request(self, messages: list[dict[str, t.Any]]) -> tuple[dict[str, t.Any], list[dict[str, t.Any]]]:
        """The summary completion's wire shape: the to-be-summarized span
        verbatim plus the compaction prompt, on the transport's OWN
        model -- the run's existing prefix makes the call a cache hit,
        and a second model's pricing/quality trade-off is not worth a
        cold one."""
        prefix, groups = split_rounds(messages)
        span = prefix + [m for group in groups for m in group]
        request = [*span, {"role": "user", "content": COMPACTION_PROMPT}]
        summary_cfg = dict(self.cfg)
        params = dict(summary_cfg.get("params") or {})
        params["max_tokens"] = self.summary_max_tokens
        summary_cfg["params"] = params
        return summary_cfg, request

    def _run_summary(self, messages: list[dict[str, t.Any]], *, force: bool = False) -> str | None:
        """One text-only completion over the to-be-summarized span.
        Returns the summary text or ``None`` on any failure (the breaker
        counts it; the loop just continues on the un-compacted list).
        The reactive ``force`` relaxes the minimum-rounds gate -- a dying
        run summarizes what exists."""
        with self.summary_lock:
            if len(split_rounds(messages)[1]) < (2 if force else MIN_ROUNDS):
                return None
            cfg, request = self._summary_request(messages)
            try:
                summary, _meta = _complete_text(cfg, request)
            except Exception as exc:  # pylint: disable=broad-except
                self.consecutive_failures += 1
                logger.warning(
                    "zjsearch compact: summary call failed (%s/%s): %s",
                    self.consecutive_failures,
                    MAX_CONSECUTIVE_FAILURES,
                    exc,
                )
                return None
            if not summary or not summary.strip():
                self.consecutive_failures += 1
                return None
            self.consecutive_failures = 0
            return summary


class _Precompute:  # pylint: disable=too-few-public-methods
    """One background summary's state: the worker thread, the span it
    covers (round count at snapshot time -- the coverage gate compares
    it against the rounds the trigger boundary will drop), and the
    published result."""

    __slots__ = ("thread", "groups_covered", "summary", "meta", "done", "lock")

    def __init__(self, groups_covered: int) -> None:
        self.thread: threading.Thread | None = None
        self.groups_covered = groups_covered
        self.summary: str | None = None
        self.meta: dict[str, t.Any] | None = None
        self.done = False
        self.lock = threading.Lock()


def _complete_text(
    cfg: dict[str, t.Any],
    messages: list[dict[str, t.Any]],
    *,
    tally: t.Any = None,
) -> "tuple[str, dict[str, t.Any] | None]":
    """One bounded plain-text completion on the shared loop (no tools, no
    reasoning relay).  Raises on transport failure / timeout.  Returns
    ``(text, finish meta)`` -- the meta carries the call's usage for the
    caller to fold (``tally`` folds it right here instead when given)."""
    stream = LlmStream(
        cfg,
        messages,
        relay_reasoning=False,
        tools=None,
    )
    chunks: list[str] = []
    meta: dict[str, t.Any] | None = None
    deadline = time.monotonic() + SUMMARY_TOTAL_TIMEOUT
    first = True
    try:
        while True:
            budget = min(
                SUMMARY_FIRST_EVENT_TIMEOUT if first else 30.0,
                max(0.5, deadline - time.monotonic()),
            )
            kind, payload = stream.wait_event(budget)
            first = False
            if kind == "timeout":
                if time.monotonic() >= deadline:
                    stream.cancel()
                    raise TimeoutError("compaction summary timed out")
                continue
            if kind == "delta":
                chunks.append(str(payload or ""))
            elif kind == "finish":
                if tally is not None:
                    try:
                        tally.absorb(payload)
                    except Exception:  # pylint: disable=broad-except
                        pass
                meta = payload if isinstance(payload, dict) else None
                break
            elif kind in ("error", "end"):
                if kind == "error":
                    raise RuntimeError(str(payload or "summary stream failed"))
                break
    finally:
        stream.cancel()
    return "".join(chunks), meta
