#!/usr/bin/env python3
import json
import os
import select
import sys
import termios
import time
import tty

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from motor_control.hardware import ServoMotor, SIM_MODE, engage_softly
from motor_control.motor_controller import ROBOT_CFG

OUT = os.path.join(os.path.dirname(__file__), "..", "config", "head_forward.json")
STEP_S = 0.04
RAMP_DEG = 1.0


def make(name):
    spec = ROBOT_CFG["motors"][name]
    lo, hi = spec.get("servo_range", [0, 270])
    m = ServoMotor(channel=spec["channel"], robot_range=(lo, hi),
                   offset=0.0, servo_range=(lo, hi),
                   pulse_range_us=tuple(spec.get("pulse", (500, 2500))))
    return m, spec


def ramp(motor, current, target):
    step = RAMP_DEG if target > current else -RAMP_DEG
    a = current
    while abs(target - a) > RAMP_DEG:
        a += step
        motor.set_angle(a, force=True)
        time.sleep(STEP_S)
    motor.set_angle(target, force=True)
    return target


def main() -> int:
    if SIM_MODE:
        print("No servo hardware (SIM mode) — run on the robot.")
        return 1
    pitch, pspec = make("head_pitch")
    yaw, yspec = make("head_yaw")
    ylo, yhi = yspec.get("servo_range", [0, 270])
    p = float(pspec["offset"])
    y = (ylo + yhi) / 2.0
    print(__doc__)
    print("engaging softly: pitch at its resting position, yaw at centre...")
    engage_softly(pitch, p)
    engage_softly(yaw, y)
    print(f"starting at pitch={p:.0f} yaw={y:.0f} (servo degrees)")
    print("raise the head with 'w' — small steps; if the servo ever buzzes or")
    print("shakes, you have hit a mechanical stop: back off one step at once.")

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    tty.setcbreak(fd)
    saved = False
    try:
        while True:
            if select.select([sys.stdin], [], [], 0.1)[0]:
                k = sys.stdin.read(1)
                if k == "q":
                    return 1
                if k in ("\r", "\n"):
                    saved = True
                    break
                delta = {"w": ("p", +2), "s": ("p", -2), "W": ("p", +10), "S": ("p", -10),
                         "a": ("y", +3), "d": ("y", -3), "A": ("y", +10), "D": ("y", -10)}.get(k)
                if not delta:
                    continue
                axis, d = delta
                if axis == "p":
                    lo, hi = pspec.get("servo_range", [0, 270])
                    p = ramp(pitch, p, max(lo, min(hi, p + d)))
                else:
                    lo, hi = yspec.get("servo_range", [0, 270])
                    y = ramp(yaw, y, max(lo, min(hi, y + d)))
                print(f"\rpitch={p:.0f} yaw={y:.0f}    ", end="", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        if not saved:
            pitch.stop(); yaw.stop()
            print("\nexited without saving; head released")
            return 1

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump({"head_pitch_offset": p, "head_yaw_offset": y,
                   "note": "servo-space angles meaning 'looking forward'; "
                           "applied as offsets so robot-angle 0 == forward"}, f, indent=2)
    print(f"\nsaved -> {os.path.abspath(OUT)}")
    print("head stays in this position; motor_controller will return here at every init.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
