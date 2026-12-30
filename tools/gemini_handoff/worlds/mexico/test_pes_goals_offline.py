"""Offline ball-rule regressions; these simulated frames are not gameplay proof."""

import unittest

import test_pes_switch_offline as fixture


class GoalHeightTests(unittest.TestCase):
    def setUp(self):
        self.env = fixture.SwitchChargeTests("test_same_player_preserves_charge")
        self.env.setUp()
        self.env.ball.phase = "playing"
        self.env.ball.mode = "match"
        self.env.ball.home = 0
        self.env.pes.chargingShot = False
        self.env.lua.execute(
            """for i = 1, math.huge do
                local name = debug.getupvalue(Update, i)
                if name == nil then error('missing groundY') end
                if name == 'groundY' then debug.setupvalue(Update, i, 78.72); break end
            end
            self.transform.position.x = 181.2
            self.transform.position.z = 128
            CS.UnityEngine.Time.deltaTime = 1 / 60"""
        )

    def test_low_ball_between_posts_is_scored(self):
        self.env.lua.globals().self.transform.position.y = 78.8
        self.env.lua.globals().Update()
        self.assertEqual(self.env.ball.home, 1)

    def test_ball_far_above_crossbar_is_not_scored(self):
        self.env.lua.globals().self.transform.position.y = 88.72
        self.env.lua.globals().Update()
        self.assertEqual(self.env.ball.home, 0)

    def test_known_defender_touch_awards_home_corner(self):
        self.env.lua.execute(
            """self.transform.position.z = 140
            self.transform.position.y = 78.8
            FreshCup.possession = 'home'
            FreshCup.lastTouch = 'fresh-away-06'
            FreshCup.playerInfo['fresh-away-06'] = { team = 'away' }"""
        )
        self.env.lua.globals().Update()
        self.assertEqual(self.env.pes.lastSetPiece, "CORNER:home")

    def test_known_away_touch_awards_home_throw_in(self):
        self.env.lua.execute(
            """self.transform.position.x = 128
            self.transform.position.z = 163
            self.transform.position.y = 78.8
            FreshCup.possession = 'home'
            FreshCup.lastTouch = 'fresh-away-06'
            FreshCup.playerInfo['fresh-away-06'] = { team = 'away' }"""
        )
        self.env.lua.globals().Update()
        self.assertEqual(self.env.pes.lastSetPiece, "THROW-IN:home")


if __name__ == "__main__":
    unittest.main(verbosity=2)
