# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""AI Search executor: the REFEREE -- the fail-open decision gates.

Every gate here is ONE small structured completion (or decision-model pass)
that advises the researcher or guards the writer's inputs: the plan
review (subtask sharpening), the coverage referee (per-round done/thin
advice), the pre-write evidence check (a source that fails its noul is
marked do-not-cite in the feed).  Every gate FAILS OPEN: a dead
decision model degrades to no advice, never to a broken round."""

import concurrent.futures
import logging
import time
import typing as t


from searx.zjsearch.ai.llm import decision, decision_view
from searx.zjsearch.ai.llm.decision import features as decision_features

logger = logging.getLogger(__name__)

_REFEREE_MAX = 4
"""The coverage referee grades at most this many open subtasks per
round (the advice note stays one readable block)."""


_PLAN_REVIEW_CUTOFF = 0.5
_PLAN_COMPLETE_INSTRUCTION = (
    "Does the subtask list cover EVERY listed deliverable entity "
    "(each entity the final answer makes claims about must be researched by some subtask)?"
)


def _plan_review_instruction() -> str:
    """The plan review's question.  Prompts are ENGLISH-ONLY; the
    subtask titles themselves carry their original language."""
    return "Can this subtask be researched through independent web searches (concrete, searchable, not dependent on another subtask's conclusion)?"


class RefereeMixin:  # pylint: disable=no-member, too-few-public-methods
    """The plan review, the coverage referee and the evidence check
    (the composed Searches state's members are inherent to the mixin
    pattern)."""

    def _plan_review(self, items: list[dict[str, t.Any]]) -> None:
        """The plan REVIEW (fail-open): one decision pass asks per subtask
        whether it is independently researchable -- a muddled plan gets
        one early sharpen-note (the task feed carries it) instead of
        three wasted rounds; the tokens join the run's
        ``usage.decision`` account and the verdict joins the ledger."""
        review = decision_features("plan_review")
        if not items or not review.get("enabled") or not decision.available():
            return
        try:
            max_tasks = int(review.get("max_tasks", 4) or 4)
            questions = {
                f"task_{i}": {
                    "type": "noul",
                    "instructions": _plan_review_instruction(),
                }
                for i, item in enumerate(items[:max_tasks])
            }
            # the deliverable-ENTITY check rides the same forward pass:
            # when the run knows entities the final answer depends on (the
            # report outline's screen or the single-write entity gate),
            # plan completeness is askable -- an uncovered entity reads as
            # an incomplete plan, not a weak subtask
            entities = [str(x) for x in list(getattr(self, "deliverable_entities", []) or []) if str(x)]
            if entities:
                questions["plan_complete"] = {
                    "type": "noul",
                    "instructions": _PLAN_COMPLETE_INSTRUCTION,
                }
            judge_state: dict[str, t.Any] = {"subtasks": [str(item.get("title") or "") for item in items[:max_tasks]]}
            if entities:
                judge_state["deliverable_entities"] = entities
            started = time.monotonic()
            out = decision.evaluate(judge_state, questions, timeout=5.0, account=self.account)
            answers = out.get("answers") if isinstance(out, dict) else None
            if not isinstance(answers, dict) or not answers:
                return
            if entities:
                complete = answers.get("plan_complete")
                if isinstance(complete, dict) and float(complete.get("noul") or 1.0) < 0.5:
                    self.entity_gap = entities
            self.weak_tasks = [
                str(items[int(name.split("_")[1])].get("title") or "")[:80]
                for name, answer in answers.items()
                if isinstance(answer, dict)
                and float(answer.get("noul") or 1.0) < 0.5
                and name.startswith("task_")
                and int(name.split("_")[1]) < len(items)
            ]
            view_items: list[dict[str, t.Any]] = []
            for name, answer in answers.items():
                if not isinstance(answer, dict) or not isinstance(answer.get("noul"), (int, float)):
                    continue
                noul = float(answer["noul"])
                if name.startswith("task_") and name.split("_")[1].isdigit():
                    idx = int(name.split("_")[1])
                    if idx >= min(len(items), max_tasks):
                        continue
                    label = str(items[idx].get("title") or "") or name
                    status = "pass" if noul >= _PLAN_REVIEW_CUTOFF else "warn"
                elif name == "plan_complete":
                    label = _PLAN_COMPLETE_INSTRUCTION
                    status = "pass" if noul >= _PLAN_REVIEW_CUTOFF else "fail"
                else:
                    continue
                view_items.append(
                    decision_view.noul_view_item(
                        name,
                        label,
                        value=noul,
                        threshold=_PLAN_REVIEW_CUTOFF,
                        polarity="for",
                        status=status,
                    )
                )
            target = " / ".join(str(item.get("title") or "")[:60] for item in items[:max_tasks])
            self.judgments.append(
                {
                    "id": decision_view.stable_decision_id(
                        "plan_review", {"round": getattr(self, "round_no", None), "target": target, "answers": answers}
                    ),
                    "purpose": "plan_review",
                    "question": (
                        "Plan review: per subtask independently researchable and plan covers deliverables "
                        "(noul 0-1, cutoff 0.5)"
                    ),
                    "target": target,
                    "tasks": len(items[:max_tasks]),
                    "weak": len(self.weak_tasks),
                    "answers": answers,
                    "record_questions": [
                        {"name": name, "instructions": str(q.get("instructions") or "")}
                        for name, q in questions.items()
                    ],
                    "view": decision_view.build_decision_view(view_items, threshold=_PLAN_REVIEW_CUTOFF),
                    "ms": int((time.monotonic() - started) * 1000),
                }
            )
        except Exception:  # pylint: disable=broad-except
            pass

    def _referee_questions(self, open_tasks: list[dict[str, t.Any]]) -> dict[str, dict[str, t.Any]]:
        """The coverage question per OPEN subtask (head-_REFEREE_MAX)."""
        graded = open_tasks[:_REFEREE_MAX]
        return {
            f"task_{i}": {
                "type": "noul",
                "instructions": "Do THIS round's new source titles sufficiently cover the subtask (enough to support the final answer)?",
            }
            for i, _task in enumerate(graded)
        }

    def _coverage_referee(self, feeds: list[str | None]) -> None:
        """Grade OPEN subtasks against THIS round's new source titles -- one
        noul per subtask (did this round's material cover it?) -- and advise
        the model through a feed note (done candidates / thin evidence).
        NEVER writes statuses: the update_plan TOOL is the plan's single
        writer; the raw nouls land in the Decisions card via the judgment
        ledger."""
        cov = decision_features("coverage")
        if not cov.get("enabled") or not decision.available():
            return
        open_tasks = [t for t in self.coverage.task_list if t.get("status") != "done"]
        if not open_tasks or not self.round_new_titles:
            return
        questions = self._referee_questions(open_tasks)
        started = time.monotonic()
        try:
            out = decision.evaluate(
                {
                    "subtasks": [str(t.get("title") or "") for t in open_tasks[:_REFEREE_MAX]],
                    "new_source_titles": self.round_new_titles[:20],
                },
                questions,
                timeout=8.0,
                account=self.account,
            )
        except Exception:  # pylint: disable=broad-except
            return
        answers = out.get("answers") if isinstance(out, dict) else None
        if not isinstance(answers, dict) or not answers:
            return
        done_min = float(cov.get("done_min", 0.6))
        done_candidates, thin = [], []
        signature: list[tuple[str, str]] = []
        view_items: list[dict[str, t.Any]] = []
        for name, answer in answers.items():
            if not name.startswith("task_"):
                continue
            idx = int(name.split("_")[1])
            if idx >= len(open_tasks):
                continue
            noul = float(answer.get("noul") or 0.0) if isinstance(answer, dict) else 0.0
            full_title = str(open_tasks[idx].get("title") or "")
            title = full_title[:60]
            covered = noul >= done_min
            signature.append((title, "done" if covered else "thin"))
            (done_candidates if covered else thin).append(title)
            view_items.append(
                decision_view.noul_view_item(
                    name,
                    full_title or title or name,
                    value=noul,
                    threshold=done_min,
                    polarity="for",
                    status="pass" if covered else "fail",
                )
            )
        # the Decisions card only learns of a verdict when it CHANGED: the
        # referee re-grades the same open subtasks every round, and eleven
        # identical rows read as noise, not assurance
        if tuple(signature) != self._referee_signature:
            self._referee_signature = tuple(signature)
            self.judgments.append(
                {
                    "id": decision_view.stable_decision_id(
                        "coverage",
                        {
                            "round": getattr(self, "round_no", None),
                            "target": " / ".join(str(t.get("title") or "")[:60] for t in open_tasks[:_REFEREE_MAX]),
                            "answers": answers,
                        },
                    ),
                    "purpose": "coverage",
                    "question": "Per open subtask: covered by this round's new sources (noul 0-1, above threshold suggests done)",
                    "target": " / ".join(str(t.get("title") or "")[:60] for t in open_tasks[:_REFEREE_MAX]),
                    "answers": answers,
                    "view": decision_view.build_decision_view(view_items, threshold=done_min),
                    "ms": int((time.monotonic() - started) * 1000),
                }
            )
        advice = []
        if done_candidates:
            advice.append(
                "covered -- suggest marking done via update_plan: "
                + "; ".join('"' + t + '"' for t in done_candidates[:3])
            )
        if thin:
            advice.append(
                "thin evidence: "
                + "; ".join('"' + t + '"' for t in thin[:3])
                + " -- keep searching from another angle or adjust the plan"
            )
        if advice:
            self._append_note(feeds, "(plan referee: " + " | ".join(advice) + ")")

    def evidence_check(self) -> list[dict[str, t.Any]]:  # pylint: disable=too-many-locals, too-many-statements
        """The PRE-WRITE verification pass (the strip's verification
        stage), BOTH halves in ONE pool submission: the deep sources the
        writer will lean on get one noul each (does this source
        materially contribute reliable evidence for the question?) and
        the ledger's load-bearing FIGURES get one contradicted-noul each
        against the run's own corpus (BM25 retrieves the evidence a
        finding touches -- the finding's own chunk does not vouch for
        itself).  The two passes used to run back-to-back with a private
        4-worker pool each -- pure added wall time at the write
        boundary, the verdict sets are independent.  Failing sources are
        flagged DO-NOT-CITE, contradicted findings marked ``contested``
        (the writer's findings block renders the marker: present the
        disagreement, never average); the whole pass lands in the
        Decisions card.  Fail-open everywhere: no decision model, no
        candidates -- an empty list, the writer writes from
        everything."""
        src_gate = decision_features("evidence_check")
        claim_gate = decision_features("claim_check")
        src_on = bool(src_gate.get("enabled")) and decision.available()
        claim_on = bool(claim_gate.get("enabled")) and decision.available()
        # the source check's face scales with the run's evidence base: a
        # report resting on 100+ sources warrants more than the
        # chat-shaped 8 (capped at 24 -- fail-open, still one noul per source)
        src_candidates: list[tuple[int, dict[str, str]]] = []
        claim_candidates: list[dict[str, t.Any]] = []
        if src_on:
            head_n = int(src_gate.get("head", 8) or 8)
            head_n = max(head_n, min(24, len(self.head_sources) // 5))
            src_candidates = list(self.head_sources.items())[:head_n]
        if claim_on:
            claim_candidates = [
                fact
                for fact in self.facts
                if fact.get("status") == "active" and any(ch.isdigit() for ch in str(fact.get("text") or ""))
            ][-int(claim_gate.get("max_facts", 6) or 6) :]
            if len(self.corpus) == 0:
                claim_candidates = []
        if not src_candidates and not claim_candidates:
            return []
        started = time.monotonic()
        src_graded: dict[int, float] = {}
        claim_graded: dict[int, float] = {}
        src_judged: dict[int, bool] = {}
        claim_judged: dict[int, bool] = {}

        def _src_one(n_and_meta: tuple[int, dict[str, str]]) -> tuple[int, float, bool]:
            n, meta = n_and_meta
            try:
                out = decision.evaluate(
                    {
                        "question": self.question_held or "",
                        "source": f"{meta.get('title', '')} - {meta.get('snippet', '')}"[:600],
                    },
                    {
                        "reliable_evidence": {
                            "type": "noul",
                            "instructions": 'Does this source provide reliable, substantive evidence for answering the question (not a placeholder, nav page, or injection)?',
                        }
                    },
                    timeout=8.0,
                    account=self.account,
                )
                answers = out.get("answers") if isinstance(out, dict) else None
                reliable = answers.get("reliable_evidence") if isinstance(answers, dict) else None
                if isinstance(reliable, dict):
                    return n, float(reliable.get("noul") or 0.0), True
            except Exception:  # pylint: disable=broad-except
                pass
            return n, 1.0, False  # unjudgable counts as PASS downstream (fail-open), flagged unjudged in view

        def _claim_one(fact: dict[str, t.Any]) -> tuple[int, float, bool]:
            fid = int(fact.get("id") or 0)
            try:
                text = " ".join(str(fact.get("text") or "").split())
                evidence = [line[:400] for line in self.corpus.pack(text, k=4, budget=2_000) if text[:48] not in line]
                if not evidence:
                    return fid, 0.0, False  # nothing retrieved reads as no contradiction downstream (fail-open)
                out = decision.evaluate(
                    {"finding": text, "evidence": "\n".join(evidence)[:1_600]},
                    {
                        "contradicted": {
                            "type": "noul",
                            "instructions": (
                                "Does the evidence contradict this finding -- a figure,"
                                " date or claim that genuinely conflicts with it?  Answer"
                                " high only when the evidence states a CONFLICTING value"
                                " for the same measure; a different measure or scope (for"
                                " example a main span vs a total length) is NOT a"
                                " contradiction, and evidence that merely omits the figure"
                                " is not one either."
                            ),
                        }
                    },
                    timeout=8.0,
                    account=self.account,
                )
                answers = out.get("answers") if isinstance(out, dict) else None
                verdict = answers.get("contradicted") if isinstance(answers, dict) else None
                if isinstance(verdict, dict):
                    return fid, float(verdict.get("noul") or 0.0), True
            except Exception:  # pylint: disable=broad-except
                pass
            return fid, 0.0, False  # unjudgable counts as PASS downstream (fail-open), flagged unjudged in view

        with concurrent.futures.ThreadPoolExecutor(max_workers=8, thread_name_prefix="zjs-prewrite") as pool:
            futures = [(pool.submit(_src_one, cand), src_graded, src_judged, cand[0]) for cand in src_candidates]
            futures += [
                (pool.submit(_claim_one, fact), claim_graded, claim_judged, int(fact.get("id") or 0))
                for fact in claim_candidates
            ]
            for fut, graded, judged_map, key in futures:
                _key, score, judged_ok = fut.result()
                graded[key] = score
                judged_map[key] = judged_ok
        events: list[dict[str, t.Any]] = []
        if src_candidates:
            # NAMED-VERDICT-MAP shape: one noul per deep source (name s_<n>),
            # labels in record.questions -- the client's generic renderer needs
            # zero per-purpose branches
            pass_min = float(src_gate.get("pass_min", 0.45))
            failing = sorted(n for n, score in src_graded.items() if score < pass_min)
            src_meta = dict(src_candidates)
            src_view_items: list[dict[str, t.Any]] = []
            for n, score in sorted(src_graded.items()):
                judged = src_judged.get(n, False)
                source_title = str(self.entries.get(n, {}).get("title") or "") or str(
                    src_meta.get(n, {}).get("title") or ""
                )
                src_view_items.append(
                    decision_view.noul_view_item(
                        f"s_{n}",
                        source_title or f"Deep source [{n}]",
                        value=score if judged else None,
                        threshold=pass_min,
                        polarity="for",
                        status=("pass" if score >= pass_min else "fail") if judged else "pending",
                        ref=int(n),
                    )
                )
            answers_map = {
                f"s_{n}": {"type": "noul", "noul": round(score, 2)} for n, score in sorted(src_graded.items())
            }
            entry = {
                "id": decision_view.stable_decision_id(
                    "evidence",
                    {"round": getattr(self, "round_no", None), "answers": answers_map, "judged": src_judged},
                ),
                "purpose": "evidence",
                "question": "Per deep source: reliable substantive evidence (noul 0-1, low scores flagged do-not-cite)",
                "target": f"pre-write check of {len(src_candidates)} deep sources",
                "answers": answers_map,
                "record_questions": [
                    {
                        "name": f"s_{n}",
                        "instructions": f"Deep source [{n}]: {str(self.entries.get(n, {}).get('title') or '')[:120]}",
                    }
                    for n, _score in sorted(src_graded.items())
                ],
                "failing": failing,
                "view": decision_view.build_decision_view(src_view_items, threshold=pass_min),
                "ms": int((time.monotonic() - started) * 1000),
            }
            self.judgments.append(entry)
            if failing:
                note = (
                    "(evidence audit: sources "
                    + ", ".join(f"[{n}]" for n in failing)
                    + " FAILED the pre-write evidence check -- do NOT cite them;"
                    " answer from the remaining sources.)"
                )
                self.feed.append(note)
                self.feed_chars += len(note)
            # the wire batch (the loop streams it BEFORE the writer opens): a
            # DECISIONS event, not the bare ledger entry
            events.append({"e": "decisions", "round": self.round_no, "items": [entry]})
        if claim_candidates:
            contradict_min = float(claim_gate.get("contradict_min", 0.55))
            failing = sorted(fid for fid, score in claim_graded.items() if score >= contradict_min)
            heads = {
                int(fact.get("id") or 0): " ".join(str(fact.get("text") or "").split())[:80]
                for fact in claim_candidates
            }
            facts_by_id = {int(fact.get("id") or 0): fact for fact in claim_candidates}
            claim_view_items: list[dict[str, t.Any]] = []
            for fid, score in sorted(claim_graded.items()):
                judged = claim_judged.get(fid, False)
                fact = facts_by_id.get(fid) or {}
                statement = " ".join(str(fact.get("text") or "").split())
                claim_view_items.append(
                    decision_view.noul_view_item(
                        f"f_{fid}",
                        f"Finding #{fid}",
                        value=score if judged else None,
                        threshold=contradict_min,
                        polarity="against",
                        status="pending" if not judged else ("warn" if score >= contradict_min else "pass"),
                        sources=decision_view.clean_source_numbers(fact.get("refs")),
                        subject=statement or None,
                    )
                )
            answers_map = {
                f"f_{fid}": {"type": "noul", "noul": round(score, 2)} for fid, score in sorted(claim_graded.items())
            }
            entry = {
                "id": decision_view.stable_decision_id(
                    "claim_check",
                    {"round": getattr(self, "round_no", None), "answers": answers_map, "judged": claim_judged},
                ),
                "purpose": "claim_check",
                "question": "Per load-bearing finding: contradicted by the retrieved evidence? (noul 0-1, high scores mark the finding contested)",
                "target": f"pre-write check of {len(claim_candidates)} ledger figures",
                "answers": answers_map,
                "record_questions": [
                    {"name": f"f_{fid}", "instructions": f"Finding #{fid}: {head}"}
                    for fid, head in sorted(heads.items())
                ],
                "failing": failing,
                "view": decision_view.build_decision_view(claim_view_items, threshold=contradict_min),
                "ms": int((time.monotonic() - started) * 1000),
            }
            self.judgments.append(entry)
            if failing:
                by_id = {int(fact.get("id") or 0): fact for fact in self.facts}
                contested = []
                for fid in failing:
                    fact = by_id.get(fid)
                    if fact is not None:
                        fact["contested"] = True
                        contested.append(heads.get(fid, ""))
                note = (
                    "(claim audit: finding(s) "
                    + "; ".join(f'"{head}"' for head in contested[:3] if head)
                    + " CONTRADICT the gathered evidence -- do NOT state them as"
                    " settled fact: present the disagreement in its own sentence"
                    " or verify before leaning on them.)"
                )
                self.feed.append(note)
                self.feed_chars += len(note)
            events.append({"e": "decisions", "round": self.round_no, "items": [entry]})
        return events
