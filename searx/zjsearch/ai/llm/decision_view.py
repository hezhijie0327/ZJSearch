# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""Calibrated ``view`` payloads for decision-model gate records.

Pure stdlib helpers (no SDK or server imports) shared by the preflight
gates (``api.routes.search``), the referee / entity gates (``tasks``) and
the ``evaluate`` tool handler.  Every producer keeps its legacy wire
fields (``answer`` / ``answers`` / ``record_questions`` / ``failing``)
untouched and attaches a ``view`` describing ONLY real values, real gate
config thresholds and honest statuses: ``pending`` + omitted ``value``
when the gate failed open without a model judgment, never a fabricated
pass or a fabricated threshold.
"""

import hashlib
import json
import math
import typing as t


def _num(value: t.Any) -> float | None:
    """A finite int/float (bools excluded) or ``None``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _clean(fields: dict[str, t.Any]) -> dict[str, t.Any]:
    """Drop ``None`` values (``0`` / ``False`` / ``0.0`` are real values and stay)."""
    return {key: value for key, value in fields.items() if value is not None}


def _numeric_map(value: t.Any) -> dict[str, float] | None:
    if not isinstance(value, dict):
        return None
    out = {str(key): number for key, raw in value.items() if (number := _num(raw)) is not None}
    return out or None


def _legend_map(value: t.Any) -> dict[str, str] | None:
    if isinstance(value, dict):
        out = {str(key): str(raw) for key, raw in value.items() if raw is not None}
    elif isinstance(value, (list, tuple)):
        out = {str(index): str(raw) for index, raw in enumerate(value) if raw is not None}
    else:
        return None
    return out or None


def clean_source_numbers(values: t.Any) -> list[int] | None:
    """Clean integer citation numbers (deduplicated, original order), or ``None``."""
    if not isinstance(values, (list, tuple)):
        return None
    out: list[int] = []
    for raw in values:
        if isinstance(raw, bool):
            continue
        if isinstance(raw, int):
            number = raw
        elif isinstance(raw, float) and math.isfinite(raw) and raw.is_integer():
            number = int(raw)
        elif isinstance(raw, str) and raw.strip().lstrip("-").isdigit():
            number = int(raw.strip())
        else:
            continue
        if number > 0 and number not in out:
            out.append(number)
    return out or None


def stable_decision_id(purpose: str, seed: object) -> str:
    """Deterministic short id from ``(purpose, seed)`` (canonical JSON + sha1).

    No randomness or wall clock: replaying the journal or rebuilding the same
    judgment yields the identical id, while distinct inputs mint distinct ids.
    """
    canonical = json.dumps([str(purpose), seed], sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))
    return "dec_" + hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:12]


def build_decision_view(
    items: list[dict[str, t.Any]],
    threshold: float | None = None,
    outcome: str | None = None,
) -> dict[str, t.Any]:
    """The ``{"version": 1, "items": [...]}`` envelope with optional real metadata."""
    view: dict[str, t.Any] = {"version": 1, "items": [_clean(dict(item)) for item in items]}
    if threshold is not None:
        view["threshold"] = float(threshold)
    if outcome:
        view["outcome"] = str(outcome)
    return view


def noul_view_item(
    key: str,
    label_text: str,
    *,
    value: float | None = None,
    threshold: float | None = None,
    polarity: str | None = None,
    status: str | None = None,
    ref: int | None = None,
    sources: list[int] | None = None,
    subject: str | None = None,
    note: str | None = None,
    confidence: float | None = None,
) -> dict[str, t.Any]:
    """One ``noul`` view item; omit ``value`` (and set ``status="pending"``) when unjudged."""
    return _clean(
        {
            "key": str(key),
            "kind": "noul",
            "label_text": str(label_text),
            "value": value,
            "threshold": float(threshold) if threshold is not None else None,
            "polarity": polarity,
            "status": status,
            "ref": int(ref) if ref is not None else None,
            "sources": clean_source_numbers(sources),
            "subject": subject or None,
            "note": note or None,
            "confidence": confidence,
        }
    )


def choice_view_item(
    key: str,
    label_text: str,
    chosen: str,
    *,
    probabilities: dict[str, float] | None = None,
    polarity: str | None = None,
    status: str | None = None,
    note: str | None = None,
    confidence: float | None = None,
) -> dict[str, t.Any]:
    """One ``choice`` view item (no threshold gauge)."""
    return _clean(
        {
            "key": str(key),
            "kind": "choice",
            "label_text": str(label_text),
            "chosen": str(chosen),
            "probabilities": _numeric_map(probabilities),
            "polarity": polarity,
            "status": status,
            "note": note or None,
            "confidence": confidence,
        }
    )


def score_view_item(
    key: str,
    label_text: str,
    *,
    value: float | int | None = None,
    scale_max: float | int | None = None,
    legend: dict[str, str] | None = None,
    probabilities: dict[str, float] | None = None,
    threshold: float | None = None,
    polarity: str | None = None,
    status: str | None = None,
    confidence: float | None = None,
) -> dict[str, t.Any]:
    """One ``score`` view item carrying raw rung ``value`` + ``scale_max`` + legend."""
    return _clean(
        {
            "key": str(key),
            "kind": "score",
            "label_text": str(label_text),
            "value": value,
            "scale_max": scale_max,
            "legend": _legend_map(legend),
            "probabilities": _numeric_map(probabilities),
            "threshold": float(threshold) if threshold is not None else None,
            "polarity": polarity,
            "status": status,
            "confidence": confidence,
        }
    )


def _key_num(key: t.Any) -> float | None:
    if isinstance(key, bool):
        return None
    try:
        number = float(key)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def score_scale_max(answer: t.Any, question: t.Any = None) -> int | float | None:
    """The real top rung of a ``score`` answer (from legend/probability keys,
    falling back to the question's criteria ladder length - 1)."""
    rec = answer if isinstance(answer, dict) else {}
    legend = rec.get("legend")
    keys: list[float] = []
    probabilities = rec.get("probabilities")
    if isinstance(probabilities, dict):
        keys.extend(num for k in probabilities for num in [_key_num(k)] if num is not None)
    if isinstance(legend, dict):
        keys.extend(num for k in legend for num in [_key_num(k)] if num is not None)
    elif isinstance(legend, list) and len(legend) > 1:
        keys.append(float(len(legend) - 1))
    if keys:
        top = max(keys)
        if top > 0:
            return int(top) if top.is_integer() else top
    if isinstance(question, dict) and isinstance(question.get("criteria"), list) and len(question["criteria"]) > 1:
        return len(question["criteria"]) - 1
    return None


def evaluate_view_items(
    answers: t.Any,
    record_questions: list[dict[str, t.Any]] | None,
    questions: dict[str, dict[str, t.Any]] | None = None,
    *,
    include_confidence: bool = True,
) -> list[dict[str, t.Any]]:
    """Calibrated view items for the model-invoked ``evaluate`` tool.

    Preserves each answer's real ``probabilities`` / ``legend`` / ``value`` /
    ``chosen`` / ``scale_max`` and uses the question's real instruction text as
    the label.  No ``threshold`` and no ``status`` (the model judged no pass/fail
    gate), and no ``confidence`` when ``include_confidence`` is False (the chat
    fallback's hardcoded 0.5 confidence is not a calibrated probability).
    """
    labels: dict[str, str] = {}
    for entry in record_questions or []:
        if isinstance(entry, dict) and entry.get("name"):
            text = str(entry.get("instructions") or "").strip()
            if text:
                labels[str(entry["name"])] = text
    out: list[dict[str, t.Any]] = []
    if not isinstance(answers, dict):
        return out
    for name, answer in answers.items():
        if not isinstance(answer, dict):
            continue
        key = str(name)
        label = labels.get(key) or ""
        if not label and isinstance(questions, dict) and isinstance(questions.get(key), dict):
            label = str(questions[key].get("instructions") or "").strip()
        if not label:
            label = key
        raw_conf = answer.get("confidence") if include_confidence else None
        confidence = _num(raw_conf)
        qtype = str(answer.get("type") or "")
        if qtype == "choice" or (not qtype and ("choice" in answer or "chosen" in answer)):
            chosen = answer.get("choice") or answer.get("chosen")
            if chosen:
                out.append(
                    choice_view_item(
                        key,
                        label,
                        str(chosen),
                        probabilities=_numeric_map(answer.get("probabilities")),
                        confidence=confidence,
                    )
                )
        elif qtype == "score" or (not qtype and "score" in answer):
            value = _num(answer.get("score"))
            if value is not None:
                out.append(
                    score_view_item(
                        key,
                        label,
                        value=value,
                        scale_max=score_scale_max(answer, questions.get(key) if isinstance(questions, dict) else None),
                        legend=_legend_map(answer.get("legend")),
                        probabilities=_numeric_map(answer.get("probabilities")),
                        confidence=confidence,
                    )
                )
        else:
            noul = _num(answer.get("noul"))
            if noul is not None:
                out.append(noul_view_item(key, label, value=noul, confidence=confidence))
    return out
