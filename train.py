"""Train a PPO agent on a Game Boy game.

    python train.py --rom rom/kirby.gb                    # new run
    python train.py --rom rom/kirby.gb --resume runs/kirby/checkpoints/kirby_1000000_steps.zip
    tensorboard --logdir runs
"""

import argparse
import os

from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CallbackList, CheckpointCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.vec_env import SubprocVecEnv, VecFrameStack

from gbrl.env import GBEnv
from gbrl.games import GAMES


def make_env(game_name, rom, rank, seed, frame_skip, max_steps, show=False,
             start_states=(), start_prob=0.0):
    def _init():
        env = GBEnv(GAMES[game_name](), rom, frame_skip=frame_skip, max_steps=max_steps,
                    render_mode="human" if show else None, speed=0,
                    start_states=start_states, start_state_prob=start_prob)
        env = Monitor(env, info_keywords=("areas", "cells", "boss_kills", "boss_hits", "deaths", "cleared"))
        env.reset(seed=seed + rank)
        return env
    return _init


class EpisodeStats(BaseCallback):
    """Log game-specific episode stats (clear rate, rooms reached) to TensorBoard."""

    def __init__(self):
        super().__init__()
        self.eps = []

    def _on_step(self):
        for info in self.locals["infos"]:
            ep = info.get("episode")
            if ep is not None:
                self.eps.append(ep)
        return True

    def _on_rollout_end(self):
        if not self.eps:
            return
        n = len(self.eps)
        self.logger.record("game/clear_rate", sum(bool(e["cleared"]) for e in self.eps) / n)
        self.logger.record("game/clears_total", sum(bool(e["cleared"]) for e in self.eps))
        for k in ("areas", "cells", "boss_kills", "boss_hits", "deaths"):
            self.logger.record(f"game/{k}_mean", sum(e[k] for e in self.eps) / n)
            self.logger.record(f"game/{k}_max", max(e[k] for e in self.eps))
        self.eps = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="kirby", choices=list(GAMES))
    ap.add_argument("--rom", required=True)
    ap.add_argument("--envs", type=int, default=os.cpu_count() or 8)
    ap.add_argument("--steps", type=float, default=20e6, help="total env steps")
    ap.add_argument("--frame-skip", type=int, default=6)
    ap.add_argument("--max-steps", type=int, default=10000, help="max steps per episode (episodes span all lives)")
    ap.add_argument("--stack", type=int, default=4, help="frames stacked per observation")
    ap.add_argument("--resume", default=None)
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--show", action="store_true", help="open a window on env 0 (runs at full training speed)")
    ap.add_argument("--save-every", type=int, default=100_000, help="checkpoint interval in env steps")
    ap.add_argument("--start-states", nargs="*", default=[], help="extra .state files to start episodes from")
    ap.add_argument("--start-prob", type=float, default=0.5,
                    help="chance an episode uses an extra start state (only if --start-states given)")
    args = ap.parse_args()

    run_dir = args.run_dir or os.path.join("runs", args.game)
    os.makedirs(run_dir, exist_ok=True)

    env = SubprocVecEnv([make_env(args.game, args.rom, i, args.seed, args.frame_skip, args.max_steps,
                                  show=args.show and i == 0,
                                  start_states=args.start_states, start_prob=args.start_prob)
                         for i in range(args.envs)])
    env = VecFrameStack(env, args.stack)

    if args.resume:
        model = PPO.load(args.resume, env=env, tensorboard_log=run_dir)
        print(f"Resumed from {args.resume} on {model.device}")
    else:
        model = PPO(
            "CnnPolicy", env,
            n_steps=512,            # per env, so a rollout is envs * 512 steps
            batch_size=512,
            n_epochs=4,
            learning_rate=2.5e-4,
            gamma=0.99,
            gae_lambda=0.95,
            clip_range=0.1,
            ent_coef=0.01,
            vf_coef=0.5,
            tensorboard_log=run_dir,
            seed=args.seed,
            verbose=1,
        )
        print(f"New model on {model.device}")

    callbacks = CallbackList([
        CheckpointCallback(save_freq=max(args.save_every // args.envs, 1),
                           save_path=os.path.join(run_dir, "checkpoints"), name_prefix=args.game),
        EpisodeStats(),
    ])
    try:
        model.learn(total_timesteps=int(args.steps), callback=callbacks,
                    reset_num_timesteps=not args.resume)
    finally:
        model.save(os.path.join(run_dir, f"{args.game}_final"))
        env.close()


if __name__ == "__main__":
    main()
