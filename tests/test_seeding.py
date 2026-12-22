import unittest

from seeding import position_offsets, position_ratings


class PositionOffsetsTest(unittest.TestCase):
    def test_zero_and_one(self):
        self.assertEqual(position_offsets(0), [])
        self.assertEqual(position_offsets(1), [0])

    def test_odd_count_is_centered_on_zero(self):
        self.assertEqual(position_offsets(3), [1, 0, -1])
        self.assertEqual(position_offsets(5), [2, 1, 0, -1, -2])

    def test_even_count_has_more_positions_above_base(self):
        self.assertEqual(position_offsets(2), [1, 0])
        self.assertEqual(position_offsets(4), [2, 1, 0, -1])
        self.assertEqual(position_offsets(6), [3, 2, 1, 0, -1, -2])

    def test_negative_count_raises(self):
        with self.assertRaises(ValueError):
            position_offsets(-1)


class PositionRatingsTest(unittest.TestCase):
    def test_even_five_or_four_examples(self):
        ratings = position_ratings(["A", "B", "C", "D"])
        self.assertEqual(ratings, {"A": 1502.0, "B": 1501.0, "C": 1500.0, "D": 1499.0})
        ratings = position_ratings(["A", "B", "C", "D", "E"])
        self.assertEqual(
            ratings,
            {"A": 1502.0, "B": 1501.0, "C": 1500.0, "D": 1499.0, "E": 1498.0},
        )

    def test_all_fresh_ratings_are_integers(self):
        ratings = position_ratings([f"T{i}" for i in range(7)], 1500.0)
        for value in ratings.values():
            self.assertTrue(float(value).is_integer())
            self.assertIsInstance(value, float)

    def test_custom_initial_rating(self):
        self.assertEqual(
            position_ratings(["A", "B", "C"], 1200.0),
            {"A": 1201.0, "B": 1200.0, "C": 1199.0},
        )

    def test_duplicates_are_collapsed_without_extra_steps(self):
        ratings = position_ratings(["A", "A", "B", "C", "B", "D"])
        self.assertEqual(
            ratings,
            {"A": 1502.0, "B": 1501.0, "C": 1500.0, "D": 1499.0},
        )

    def test_empty_order_gives_empty_mapping(self):
        self.assertEqual(position_ratings([]), {})

    def test_seed_floor_is_zero(self):
        self.assertEqual(
            position_ratings(["A", "B", "C", "D", "E"], initial_rating=1.0),
            {"A": 3.0, "B": 2.0, "C": 1.0, "D": 0.0, "E": 0.0},
        )
        self.assertEqual(
            position_ratings(["A", "B", "C", "D"], initial_rating=0.0),
            {"A": 2.0, "B": 1.0, "C": 0.0, "D": 0.0},
        )


if __name__ == "__main__":
    unittest.main()
