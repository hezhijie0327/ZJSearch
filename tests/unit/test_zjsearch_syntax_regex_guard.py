# SPDX-License-Identifier: Apache-2.0 WITH Commons-Clause-1.0
"""The user-regex ReDoS fence: dangerous shapes degrade to escaped
literals, healthy patterns keep their regex semantics."""

import re
import unittest

from searx.plugins.advanced_search_syntax import SXNGPlugin

COMPILE = SXNGPlugin._compile_user_regex


class GuardTest(unittest.TestCase):
    def test_nested_quantifier_group_degrades(self):
        # (a+)+ compiles, but the fence must not run it as a regex
        compiled = COMPILE("(a+)+b")
        self.assertEqual(compiled.pattern, re.escape("(a+)+b"))

    def test_quantified_interval_group_degrades(self):
        compiled = COMPILE("(?:ab{2,3})*c")
        self.assertEqual(compiled.pattern, re.escape("(?:ab{2,3})*c"))

    def test_group_ending_in_optional_degrades(self):
        compiled = COMPILE("(?:ab?)+c")
        self.assertEqual(compiled.pattern, re.escape("(?:ab?)+c"))

    def test_star_stack_degrades(self):
        # no nesting at all -- four stacked star loops backtrack quartically
        compiled = COMPILE(".*.*.*.*x")
        self.assertEqual(compiled.pattern, re.escape(".*.*.*.*x"))

    def test_three_star_stack_degrades(self):
        compiled = COMPILE(".*.*.*x")
        self.assertEqual(compiled.pattern, re.escape(".*.*.*x"))

    def test_two_star_stack_compiles(self):
        # n^2 on snippet-length text is bounded -- keeps regex semantics
        self.assertEqual(COMPILE(".*x.*y").pattern, ".*x.*y")

    def test_healthy_patterns_compile_raw(self):
        for pat in (r"\d{4}-\d{2}-\d{2}", r"\b\w+\b", r"^foo.*bar$", r"(?:https?://)?example\.com", r"[0-9]{2,3}[a-z]"):
            self.assertEqual(COMPILE(pat).pattern, pat)

    def test_degraded_matches_the_literal(self):
        compiled = COMPILE(".*.*.*.*x")
        self.assertIsNotNone(compiled.search("a .*.*.*.*x b"))
        self.assertIsNone(compiled.search("plain text"))


if __name__ == "__main__":
    unittest.main()
