import unittest

from ui.sort_view import TITLE_ELLIPSIS, fit_title_lines


def measure(text):
    # Kazdy znak = 10 px, dzieki czemu testy sa niezalezne od czcionek systemowych.
    return len(text) * 10


def fit(text, width=100, max_lines=2):
    return fit_title_lines(text, width, measure, max_lines=max_lines)


class FitTitleLinesTest(unittest.TestCase):
    def test_short_title_stays_in_one_line(self):
        self.assertEqual(fit("Krotki"), "Krotki")
        self.assertEqual(fit("Ala ma"), "Ala ma")

    def test_whitespace_is_normalized(self):
        self.assertEqual(fit("  Ala\t\nma  ", width=200), "Ala ma")
        self.assertEqual(fit(""), "")
        self.assertEqual(fit("   \n\t "), "")
        self.assertEqual(fit(None), "")

    def test_title_fitting_exactly_max_width_is_not_split(self):
        self.assertEqual(fit("0123456789"), "0123456789")

    def test_wraps_to_two_lines_without_truncation(self):
        self.assertEqual(fit("abcde fghij"), "abcde\nfghij")
        self.assertEqual(fit("ab cd ef"), "ab cd ef")
        self.assertEqual(fit("abcde fghijk"), "abcde\nfghijk")
        self.assertEqual(fit("ab cd ef gh"), "ab cd ef\ngh")

    def test_three_lines_are_truncated_with_ellipsis(self):
        result = fit("aba bab ccc ddd eee")
        lines = result.split("\n")
        self.assertEqual(lines, ["aba bab", "ccc [...]"])
        self.assertTrue(lines[1].endswith(" " + TITLE_ELLIPSIS))
        for line in lines:
            self.assertLessEqual(measure(line), 100)

    def test_last_line_is_trimmed_to_fit_ellipsis(self):
        # "abcdefghij" (10 znakow) nie zmiesci sie z " [...]" (6 znakow) w 10.
        result = fit("ab cdefghij kl")
        lines = result.split("\n")
        self.assertEqual(lines[0], "ab")
        self.assertTrue(lines[1].endswith(" " + TITLE_ELLIPSIS))
        self.assertEqual(lines[1], "cdef [...]")
        for line in lines:
            self.assertLessEqual(measure(line), 100)

    def test_single_word_too_wide_is_split_and_truncated(self):
        result = fit("abcdefghijklmnopqrstuvwxy")
        lines = result.split("\n")
        self.assertEqual(lines, ["abcdefghij", "klmn [...]"])
        for line in lines:
            self.assertLessEqual(measure(line), 100)

    def test_word_longer_than_free_space_moves_to_next_line(self):
        result = fit("ab cdefghijk lm")
        lines = result.split("\n")
        self.assertEqual(lines, ["ab", "cdef [...]"])
        self.assertTrue(lines[1].endswith(TITLE_ELLIPSIS))
        self.assertLessEqual(measure(lines[1]), 100)

    def test_single_line_limit(self):
        self.assertEqual(fit("abcde fghi", max_lines=1), "abcde fghi")
        result = fit("abcde fghij klmno", max_lines=1)
        self.assertEqual(result, "abcd [...]")
        self.assertNotIn("\n", result)
        self.assertTrue(result.endswith(TITLE_ELLIPSIS))
        self.assertLessEqual(measure(result), 100)

    def test_polish_characters_and_custom_ellipsis(self):
        result = fit_title_lines(
            "Zażółć gęślą jaźń " * 4, 100, measure, max_lines=2, ellipsis="…"
        )
        lines = result.split("\n")
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…"))
        for line in lines:
            self.assertLessEqual(measure(line), 100)


if __name__ == "__main__":
    unittest.main()
