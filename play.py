"""Watch an agent play in a window.

    python play.py --rom rom/kirby.gb --model runs/kirby/kirby_final.zip
    python play.py --rom rom/kirby.gb --watch runs/kirby/checkpoints   # follow a live training run
    python play.py --rom rom/kirby.gb                                   # random actions (sanity check)
"""

import argparse
import glob
import os
import re
import time

from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv, VecFrameStack

from gbrl.env import GBEnv
from gbrl.games import GAMES


def newest_checkpoint(folder):
    files = glob.glob(os.path.join(folder, "*.zip"))
    if not files:
        return None
    # Sort by the step count in the filename, e.g. kirby_400000_steps.zip
    def steps(f):
        m = re.search(r"_(\d+)_steps", f)
        return int(m.group(1)) if m else -1
    return max(files, key=lambda f: (steps(f), os.path.getmtime(f)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="kirby", choices=list(GAMES))
    ap.add_argument("--rom", required=True)
    ap.add_argument("--model", default=None, help="a single checkpoint .zip")
    ap.add_argument("--watch", default=None, help="checkpoint folder: reload the newest before each episode")
    ap.add_argument("--episodes", type=int, default=0, help="0 = run forever")
    ap.add_argument("--frame-skip", type=int, default=6)
    ap.add_argument("--stack", type=int, default=4)
    ap.add_argument("--speed", type=int, default=1, help="emulation speed: 1 = real time, 0 = unlimited")
    # Sampling matches how the agent behaves in training; argmax often gets stuck repeating one action.
    ap.add_argument("--deterministic", action="store_true", help="always pick the most likely action")
    ap.add_argument("--stochastic", action="store_true", help=argparse.SUPPRESS)  # now the default
    args = ap.parse_args()

    env = DummyVecEnv([lambda: GBEnv(GAMES[args.game](), args.rom, frame_skip=args.frame_skip,
                                     render_mode="human", random_start_frames=0, speed=args.speed)])
    env = VecFrameStack(env, args.stack)

    model, loaded = None, None

    def maybe_load():
        nonlocal model, loaded
        path = args.model
        if args.watch:
            path = newest_checkpoint(args.watch)
            while path is None:
                print(f"waiting for a checkpoint in {args.watch} ...")
                time.sleep(10)
                path = newest_checkpoint(args.watch)
        if path and path != loaded:
            model = PPO.load(path, device="cpu")
            loaded = path
            print(f"loaded {os.path.basename(path)}")

    maybe_load()
    obs = env.reset()
    ep, total = 0, 0.0
    while args.episodes == 0 or ep < args.episodes:
        if model:
            action, _ = model.predict(obs, deterministic=args.deterministic)
        else:
            action = [env.action_space.sample()]
        obs, reward, done, info = env.step(action)
        total += reward[0]
        if done[0]:
            i = info[0]
            end = "CLEARED" if i["cleared"] else "died" if i["died"] else "stalled/timeout"
            print(f"episode {ep}: {end} reward={total:.1f} areas={i['areas']} cells={i['cells']} "
                  f"boss_kills={i['boss_kills']}")
            ep, total = ep + 1, 0.0
            maybe_load()  # obs was already reset by the VecEnv; new weights apply from here
    env.close()


if __name__ == "__main__":
    main()
