#!/usr/bin/env python3
"""Static checks for the two inquiry entry points."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


class PagesCase(unittest.TestCase):
    def page(self, name):
        return (SITE / name).read_text(encoding="utf-8")

    def test_home_form_is_direct_submission(self):
        html = self.page("index.html")
        self.assertIn('data-inquiry data-form-name="home"', html)
        self.assertIn('data-form-status', html)
        self.assertIn('name="website"', html)
        self.assertIn('js/inquiry.js', html)
        self.assertIn('css/inquiry.css', html)
        self.assertNotIn("data-mailto", html)
        self.assertNotIn("Open email draft", html)

    def test_contact_form_is_direct_submission(self):
        html = self.page("contact.html")
        self.assertIn('data-inquiry data-form-name="contact"', html)
        self.assertIn('data-form-status', html)
        self.assertIn('name="website"', html)
        self.assertIn('js/inquiry.js', html)
        self.assertIn('css/inquiry.css', html)
        self.assertNotIn("data-mailto", html)
        self.assertNotIn("Open email draft", html)

    def test_fields_are_unchanged(self):
        home = re.findall(r'<(?:input|select|textarea)\b[^>]*\bname="([^"]+)"', self.page("index.html"))
        contact = re.findall(r'<(?:input|select|textarea)\b[^>]*\bname="([^"]+)"', self.page("contact.html"))
        self.assertEqual(
            [n for n in home if n != "website"],
            ["name", "date", "email", "phone", "guests", "notes"],
        )
        self.assertEqual(
            [n for n in contact if n != "website"],
            [
                "name", "date", "email", "phone", "address", "venue",
                "venue-address", "start-time", "guests", "fountain", "notes",
            ],
        )

    def test_limits_are_present(self):
        for name in ("index.html", "contact.html"):
            html = self.page(name)
            self.assertGreaterEqual(html.count("maxlength="), 4)
            self.assertIn('maxlength="4000"', html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
