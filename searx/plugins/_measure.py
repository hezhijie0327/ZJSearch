# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The shared measurement lane behind the unit_converter and
currency_convert plugins: the number+unit measure grammar, the
first-keyword query split and the value parse.  ONE copy -- the two
plugins duplicated all three and drifted apart twice."""

from __future__ import annotations

import re
import typing as t

import babel.numbers

CONVERT_KEYWORDS = ["in", "to", "as"]

# inspired from https://stackoverflow.com/a/42475086
RE_MEASURE = r'''
(?P<sign>[-+]?)         # +/- or nothing for positive
(\s*)                   # separator: white space or nothing
(?P<number>[\d\.,]*)    # number: 1,000.00 (en) or 1.000,00 (de)
(?P<E>[eE][-+]?\d+)?    # scientific notation: e(+/-)2 (*10^2)
(\s*)                   # separator: white space or nothing
(?P<unit>\S+)           # unit of measure
'''


def split_conversion_query(query: str) -> tuple[str, str] | None:
    """Split at the FIRST keyword word and answer that one pair: later
    keywords must not re-pair the conversion ("5 usd to eur in gbp"
    answers usd->eur, cut at the next keyword -- never usd->gbp).
    ``None`` when the query carries no keyword."""
    query_parts = query.split(" ")
    if len(query_parts) < 3:
        return None
    keyword_at = [i for i, part in enumerate(query_parts) if part.lower() in CONVERT_KEYWORDS]
    if not keyword_at:
        return None
    first = keyword_at[0]
    from_query = " ".join(query_parts[:first]).strip()
    to_query = " ".join(query_parts[first + 1 : (keyword_at[1] if len(keyword_at) > 1 else None)]).strip()
    return from_query, to_query


def parse_measure(from_query: str, locale: str) -> tuple[t.Match[str], float] | None:
    """Match the measure at the head of the from-query and decode its
    value (a value-less query converts 1 by default, like the search
    engines' own converters).  ``None`` when the text is not a measure."""
    measured = re.match(RE_MEASURE, from_query, re.VERBOSE)
    if not (measured and measured.group("unit")):
        return None
    value = measured.group("sign") + (measured.group("number") or "1") + (measured.group("E") or "")
    return measured, float(babel.numbers.parse_decimal(value, locale=locale))
