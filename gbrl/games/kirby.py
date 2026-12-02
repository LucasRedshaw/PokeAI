"""Kirby's Dream Land: goal is to clear stage 1 (Green Greens, beat Whispy Woods).

RAM addresses from https://datacrystal.tcrf.net/wiki/Kirby%27s_Dream_Land/RAM_map,
PyBoy's built-in Kirby wrapper, and our own probing (tools/probe.py).

Green Greens layout as observed: area 0 (outdoors, horizontal) -> star door ->
area 2 (Poppy Bros Sr. mid-boss, then outdoors) -> "IN" door -> area 3 (inside
the tree, vertical) -> ... -> Whispy Woods. Doors are entered by pressing up.
"""

# --- RAM addresses -----------------------------------------------------------
AREA = 0xD03E         # area/room number within the stage (probed: 0, 2, 3 ...)
SCROLL_X = 0xD051     # camera X in 16 px units, resets per area (probed)
SCROLL_Y = 0xD052     # camera Y in 16 px units (probed)
KIRBY_X = 0xD05C      # Kirby X relative to screen
KIRBY_Y = 0xD05D      # Kirby Y relative to screen
HEALTH = 0xD086       # Kirby health (6 max)
LIVES = 0xD089
BOSS_HP = 0xD093      # boss health bar; 0 outside boss fights, fills up when one starts
MOUTH = 0xD094        # 0 empty, 2 full of air, 3 inhaling, 4 holding an inhaled object

BOSSES_IN_STAGE = 2   # mid-boss (Poppy Bros Sr.) then Whispy Woods  (VERIFY Whispy)


class Kirby:
    name = "kirby"
    # A = jump, B = inhale/spit, up = fly / enter door, down = swallow / duck.
    actions = [
        (),
        ("left",), ("right",), ("up",), ("down",),
        ("a",), ("b",),
        ("right", "a"), ("left", "a"),
        ("right", "b"), ("left", "b"),
        ("right", "up"), ("left", "up"),
    ]

    # Reward weights. Outcomes only: exploring, hurting/beating bosses, clearing, dying.
    # Episodes last until game over, so after a death the game's own checkpoint puts
    # Kirby back (e.g. straight back into the mid-boss fight) for another attempt.
    new_cell = 0.1             # first visit to a 16x16 px cell (per area), once per episode
    new_area = 5.0             # first entry into an area, once per episode
    hurt = -0.2                # per point of health lost
    death = -3.0               # per life lost
    boss_hit = 5.0             # per point of boss health removed
    boss_kill = 10.0
    clear = 50.0
    stall_steps = 600          # truncate after this many steps without exploring or hurting a boss

    def setup(self, pyboy):
        # PyBoy's wrapper skips boot/title/intro to the first playable frame.
        pyboy.game_wrapper.start_game()

    def _read(self, pyboy):
        m = pyboy.memory
        return {
            "area": m[AREA],
            "x": m[SCROLL_X] * 16 + m[KIRBY_X],
            "y": m[SCROLL_Y] * 16 + m[KIRBY_Y],
            "health": m[HEALTH],
            "lives": m[LIVES],
            "boss_hp": m[BOSS_HP],
        }

    def reset(self, pyboy):
        s = self._read(pyboy)
        self.prev = s
        self.cells = {(s["area"], s["x"] // 16, s["y"] // 16)}
        self.areas = {s["area"]}
        self.boss_kills = 0
        self.boss_peak = 0
        self.boss_hits = 0
        self.deaths = 0
        self.since_progress = 0

    def step(self, pyboy):
        s = self._read(pyboy)
        p = self.prev
        r = 0.0
        progressed = False

        if s["area"] not in self.areas:
            self.areas.add(s["area"])
            r += self.new_area
            progressed = True

        cell = (s["area"], s["x"] // 16, s["y"] // 16)
        if cell not in self.cells:
            self.cells.add(cell)
            r += self.new_cell
            progressed = True

        if s["health"] < p["health"]:
            r += self.hurt * (p["health"] - s["health"])

        # Death: health hits 0. The game then respawns Kirby at the area checkpoint with a
        # life fewer; on the last life it's game over.
        died = p["health"] > 0 and s["health"] == 0
        alive = p["health"] > 0 and s["health"] > 0
        if died:
            self.deaths += 1
            self.boss_peak = 0
            r += self.death

        # Boss HP fills from 0 at the start of a fight; only count drops after it peaks.
        # It also snaps to 0 when Kirby respawns, so only count drops while Kirby is alive.
        if s["boss_hp"] > p["boss_hp"]:
            self.boss_peak = max(self.boss_peak, s["boss_hp"])
        elif s["boss_hp"] < p["boss_hp"] and self.boss_peak and alive:
            r += self.boss_hit * (p["boss_hp"] - s["boss_hp"])
            self.boss_hits += p["boss_hp"] - s["boss_hp"]
            progressed = True
            if s["boss_hp"] == 0:
                self.boss_kills += 1
                self.boss_peak = 0
                r += self.boss_kill

        cleared = self.boss_kills >= BOSSES_IN_STAGE
        game_over = died and s["lives"] <= 1

        terminated = False
        if cleared:
            r += self.clear
            terminated = True
        elif game_over:
            terminated = True

        self.since_progress = 0 if progressed else self.since_progress + 1
        self.prev = s

        info = {
            "area": s["area"],
            "areas": len(self.areas),
            "cells": len(self.cells),
            "boss_kills": self.boss_kills,
            "boss_hits": self.boss_hits,
            "cleared": cleared,
            "deaths": self.deaths,
            "died": game_over,
            "stalled": self.since_progress >= self.stall_steps,
        }
        return r, terminated, info
