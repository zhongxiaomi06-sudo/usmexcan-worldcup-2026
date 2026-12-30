"""The authored ball must clear the posts and crossbar in matches and penalties."""
import itertools
import unittest

import test_pes_goals_offline as goals


class GoalMouthTests(unittest.TestCase):
    def test_ball_edges_at_both_goals(self):
        ground_center, ball_radius = 78.72, 0.24
        goal_base = ground_center - ball_radius + 0.02
        highest_center = goal_base + 2.44 - 0.065 - ball_radius
        widest_center = 3.66 - 0.065 - ball_radius
        for end, sign, margin, axis in itertools.product(
            ("home", "away"), (-1, 1), (-0.01, 0.01), ("post", "crossbar")
        ):
            with self.subTest(end=end, sign=sign, margin=margin, axis=axis):
                match = goals.GoalHeightTests("test_low_ball_between_posts_is_scored")
                match.setUp()
                env = match.env
                pos = env.lua.globals().self.transform.position
                pos.x = 181.2 if end == "home" else 74.8
                pos.y = highest_center + margin if axis == "crossbar" else ground_center
                pos.z = 128 + sign * (widest_center + margin) if axis == "post" else 128
                env.lua.globals().Update()
                self.assertEqual(env.ball[end], int(margin < 0))
                if margin > 0:
                    self.assertEqual(env.pes.setPieceCount, 1)

    def test_high_penalty_advances_once_as_a_miss(self):
        for height, scored in [(78.8, 1), (88.72, 0)]:
            with self.subTest(height=height):
                match = goals.GoalHeightTests("test_low_ball_between_posts_is_scored")
                match.setUp()
                env = match.env
                env.ball.mode = "penalty"
                env.lua.globals().self.transform.position.y = height
                env.lua.globals().Update()
                env.lua.globals().Update()
                self.assertEqual(env.ball.round, 2)
                self.assertEqual(env.ball.home, scored)


if __name__ == "__main__":
    unittest.main(verbosity=2)
