"""Create Kirby practice start states by replaying a scripted route.

    python tools/make_kirby_states.py rom/kirby.gb
Writes states/kirby_midboss.state (just through the first star door, full health).
"""
import io
import os
import sys

from pyboy import PyBoy

rom = sys.argv[1]
pb = PyBoy(rom, window="null", sound_emulated=False)
pb.set_emulation_speed(0)
pb.game_wrapper.start_game()
m = pb.memory


def step(btns, fs=6):
    m[0xD086] = 6  # keep health topped up while scripting the route
    for b in btns:
        pb.button_press(b)
    pb.tick(fs - 1, False, False)
    for b in btns:
        pb.button_release(b)
    pb.tick(1, True, False)


fly = [("right", "up")] * 2 + [("right",)] + [("right", "b")]
for t in range(262):
    step(fly[t % 4])
for _ in range(25):
    step(())
# Search for the star door: walk left/right a few steps, then press up.
base = io.BytesIO()
pb.save_state(base)
for j in list(range(0, 30)) + [-x for x in range(1, 15)]:
    base.seek(0)
    pb.load_state(base)
    for _ in range(abs(j)):
        step(("left",) if j >= 0 else ("right",))
    for _ in range(10):
        step(())
    for _ in range(6):
        step(())
        step(("up",))
        if m[0xD03E] == 2:
            break
    if m[0xD03E] == 2:
        break
for _ in range(3):
    step(())
assert m[0xD03E] == 2, f"expected to be in area 2, got {m[0xD03E]}"
m[0xD086] = 6
os.makedirs("states", exist_ok=True)
buf = io.BytesIO()
pb.save_state(buf)
open("states/kirby_midboss.state", "wb").write(buf.getvalue())
pb.screen.image.save("states/kirby_midboss.png")
print("saved states/kirby_midboss.state; area", m[0xD03E], "boss", m[0xD093], "hp", m[0xD086])
pb.stop(save=False)
