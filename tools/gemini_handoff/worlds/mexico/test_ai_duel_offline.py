import unittest

from test_pes_ai_restart_offline import AiRestartTests


class AiDuelTests(unittest.TestCase):
    def prepare(self):
        env = AiRestartTests("test_controlled_ai_does_not_move_or_claim_ball_during_restart")
        env.setUp()
        env.ball.phase = "playing"
        env.cup.pes = env.lua.table(controlledId="local-player", dribbleCooldown=0, dribblerId=None)
        env.cup.possession = "home"
        env.cup.localMoveInput = env.lua.table(x=0, z=0, sprint=False)
        env.lua.execute("duelKicks = 0")
        env.ball.Kick = env.lua.eval("function() duelKicks = duelKicks + 1; return true end")
        return env

    def test_uncontrolled_home_ai_can_play_the_ball(self):
        env = self.prepare()
        ai = env.bind_ai("fresh-home-07", 128.4)
        for _ in range(6):
            env.lua.globals().CS.UnityEngine.Time.time += 0.05
            ai.Update()
        self.assertGreater(env.lua.globals().duelKicks, 0)

    def test_second_away_player_joins_the_press(self):
        env = self.prepare()
        env.bind_ai("fresh-away-06", 128.4)
        second = env.bind_ai("fresh-away-07", 140.0)
        second.Update()
        self.assertLess(second.self.transform.position.x, 140.0)
    def test_far_ball_releases_stale_dribbler(self):
        env = self.prepare()
        env.cup.pes.controlledId = "fresh-home-04"
        env.cup.pes.dribblerId = "fresh-home-04"
        env.ball_env.self.transform.position.x = 129.05
        ai = env.bind_ai("fresh-home-04", 80.5)
        ai.Update()
        self.assertIsNone(env.cup.pes.dribblerId)


if __name__ == "__main__":
    unittest.main(verbosity=2)
