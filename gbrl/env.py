"""Game-agnostic Game Boy Gymnasium environment built on PyBoy.

All game-specific logic (button set, how to reach the starting point, memory
reads and rewards) lives in a `Game` object from `gbrl.games`. This class only
handles the emulator, actions, observations and episode bookkeeping.
"""

import io

import gymnasium as gym
import numpy as np
from pyboy import PyBoy


class GBEnv(gym.Env):
    metadata = {"render_modes": ["human", "rgb_array"]}

    def __init__(self, game, rom_path, frame_skip=6, max_steps=4096,
                 downscale=2, render_mode=None, random_start_frames=30, speed=None,
                 start_states=(), start_state_prob=0.0):
        super().__init__()
        self.game = game
        self.frame_skip = frame_skip
        self.max_steps = max_steps
        self.downscale = downscale
        self.render_mode = render_mode
        self.random_start_frames = random_start_frames

        window = "SDL2" if render_mode == "human" else "null"
        self.pyboy = PyBoy(rom_path, window=window, sound_emulated=False)
        # speed: 0 = unlimited, 1 = real time. Default: real time if shown, else unlimited.
        if speed is None:
            speed = 1 if render_mode == "human" else 0
        self.pyboy.set_emulation_speed(speed)

        # Navigate menus once, then snapshot so every reset is instant.
        self.game.setup(self.pyboy)
        self._start_state = io.BytesIO()
        self.pyboy.save_state(self._start_state)
        # Optional extra starting points (e.g. just before a boss) so hard sections get practised
        # far more often. Each reset picks one of them with probability start_state_prob.
        self._extra_states = []
        for path in start_states:
            with open(path, "rb") as f:
                self._extra_states.append(io.BytesIO(f.read()))
        self.start_state_prob = start_state_prob if self._extra_states else 0.0

        h, w = 144 // downscale, 160 // downscale
        self.observation_space = gym.spaces.Box(0, 255, (h, w, 1), dtype=np.uint8)
        self.action_space = gym.spaces.Discrete(len(game.actions))
        self.steps = 0

    def _obs(self):
        # DMG output is greyscale, so one colour channel carries all the information.
        screen = self.pyboy.screen.ndarray[::self.downscale, ::self.downscale, 0]
        return np.ascontiguousarray(screen[:, :, None])

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        state = self._start_state
        if self.start_state_prob and self.np_random.random() < self.start_state_prob:
            state = self._extra_states[int(self.np_random.integers(len(self._extra_states)))]
        state.seek(0)
        self.pyboy.load_state(state)
        # Idle a random number of frames so episodes don't all share identical RNG.
        if self.random_start_frames:
            n = int(self.np_random.integers(0, self.random_start_frames + 1))
            if n:
                self.pyboy.tick(n, False, False)
        self.pyboy.tick(1, True, False)
        self.steps = 0
        self.game.reset(self.pyboy)
        return self._obs(), {}

    def step(self, action):
        buttons = self.game.actions[int(action)]
        for b in buttons:
            self.pyboy.button_press(b)
        if self.frame_skip > 1:
            self.pyboy.tick(self.frame_skip - 1, False, False)
        for b in buttons:
            self.pyboy.button_release(b)
        self.pyboy.tick(1, True, False)

        self.steps += 1
        reward, terminated, info = self.game.step(self.pyboy)
        truncated = (not terminated) and (self.steps >= self.max_steps or info.get("stalled", False))
        return self._obs(), reward, terminated, truncated, info

    def render(self):
        if self.render_mode == "rgb_array":
            return self.pyboy.screen.ndarray[:, :, :3].copy()

    def close(self):
        self.pyboy.stop(save=False)
