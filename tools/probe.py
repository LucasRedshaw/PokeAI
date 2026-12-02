"""Scripted RAM probe: play a fixed input pattern, log RAM addresses and save screenshots.

    python tools/probe.py rom/kirby.gb --out probe_out --steps 600
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pyboy import PyBoy

WATCH = {
    "state": 0xD02C, "scrX": 0xD051, "scrX+1": 0xD052, "visX": 0xD053, "kX": 0xD05C, "kY": 0xD05D,
    "hp": 0xD086, "lives": 0xD089, "boss": 0xD093,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("--out", default="probe_out")
    ap.add_argument("--steps", type=int, default=600)
    ap.add_argument("--frame-skip", type=int, default=6)
    ap.add_argument("--shot-every", type=int, default=40)
    ap.add_argument("--pattern", default="right:20,right+a:4", help="comma list of buttons:steps, looped")
    ap.add_argument("--dump", action="store_true", help="also save full WRAM per step (npy)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    pattern = []
    for part in args.pattern.split(","):
        btns, n = part.split(":")
        pattern += [tuple(b for b in btns.split("+") if b != "none")] * int(n)

    pyboy = PyBoy(args.rom, window="null", sound_emulated=False)
    pyboy.set_emulation_speed(0)
    pyboy.game_wrapper.start_game()

    dumps = []
    print("step " + " ".join(f"{k:>6}" for k in WATCH))
    for t in range(args.steps):
        btns = pattern[t % len(pattern)]
        for b in btns:
            pyboy.button_press(b)
        pyboy.tick(args.frame_skip - 1, False, False)
        for b in btns:
            pyboy.button_release(b)
        pyboy.tick(1, True, False)
        if args.dump:
            dumps.append(bytes(pyboy.memory[0xC000:0xE000]))
        if t % 5 == 0:
            print(f"{t:4d} " + " ".join(f"{pyboy.memory[a]:6d}" for a in WATCH.values()))
        if t % args.shot_every == 0:
            pyboy.screen.image.save(os.path.join(args.out, f"s{t:04d}.png"))
    if args.dump:
        import numpy as np
        np.save(os.path.join(args.out, "wram.npy"), np.frombuffer(b"".join(dumps), np.uint8).reshape(len(dumps), -1))
    pyboy.stop(save=False)


if __name__ == "__main__":
    main()
