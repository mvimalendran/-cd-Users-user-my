import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flip_scanner.matching import (
    build_catalog_query,
    calculate_margin_pct,
    detect_condition,
    is_sealed_listing,
    normalize_title,
)


class TestMargin(unittest.TestCase):
    def test_margin_matches_spec_formula(self):
        # (market_price * (1 - fee)) - listing_price, as % of listing_price
        margin = calculate_margin_pct(market_price=200.0, listing_price=100.0, fee_pct=13)
        # net proceeds = 200 * 0.87 = 174; (174 - 100) / 100 * 100 = 74%
        self.assertAlmostEqual(margin, 74.0, places=4)

    def test_margin_none_without_price(self):
        self.assertIsNone(calculate_margin_pct(None, 100.0, 13))

    def test_margin_zero_listing_price_is_none(self):
        self.assertIsNone(calculate_margin_pct(100.0, 0, 13))

    def test_negative_margin_when_overpriced(self):
        margin = calculate_margin_pct(market_price=50.0, listing_price=100.0, fee_pct=13)
        self.assertLess(margin, 0)


class TestTitleParsing(unittest.TestCase):
    def test_normalize_strips_noise_words(self):
        normalized = normalize_title("Charizard VMAX FREE SHIPPING brand new US Seller")
        self.assertNotIn("free shipping", normalized)
        self.assertNotIn("us seller", normalized)
        self.assertIn("charizard vmax", normalized)

    def test_detect_graded_condition(self):
        self.assertEqual(detect_condition("Charizard VMAX PSA 10 Gem Mint"), "PSA 10")

    def test_detect_raw_condition(self):
        self.assertEqual(detect_condition("Umbreon VMAX Alt Art Lightly Played"), "LP")

    def test_default_condition(self):
        self.assertEqual(detect_condition("Some random title"), "Ungraded")

    def test_sealed_detection(self):
        self.assertTrue(is_sealed_listing("Pokemon 151 Booster Box Sealed"))
        self.assertFalse(is_sealed_listing("Charizard VMAX Rainbow Rare NM"))

    def test_build_catalog_query_strips_condition(self):
        query = build_catalog_query("Cynthia's Spiritomb PSA 10 Gem Mint Destined Rivals")
        self.assertNotIn("psa", query)
        self.assertIn("spiritomb", query)


if __name__ == "__main__":
    unittest.main()
