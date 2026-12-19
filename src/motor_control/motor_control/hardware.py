from __future__ import annotations
import time
from typing import Optional, Tuple
from .constants import MIN_STEP_TIME, ANGLE_EPS

try:
    import os as _os
    _os.environ.setdefault("BLINKA_FORCEBOARD", "RASPBERRY_PI_5")
    _os.environ.setdefault("BLINKA_FORCECHIP", "BCM2XXX")
    import busio, board
    from adafruit_pca9685 import PCA9685
    _i2c = busio.I2C(board.SCL, board.SDA)
    _pca = PCA9685(_i2c)
    _pca.frequency = 250
    SIM_MODE = False
except Exception as _exc:
    _pca = None
    SIM_MODE = True
    import sys
    print(f"[motor_control] SIM mode — no servo hardware ({_exc})",
          file=sys.stderr)

def _pulse_to_duty(pulse_us: float) -> int:
    if _pca is None:
        return 0
    return int(pulse_us * 65535 / (1_000_000 / _pca.frequency))

class ServoMotor:
    def __init__(
        self, channel: int, robot_range: Tuple[float, float], *,
        offset: float = 0.0, flip: bool = False,
        servo_range: Optional[Tuple[float, float]] = None,
        default_angle: float = 0.0,
        pulse_range_us: Tuple[int, int] = (500, 2500),
    ) -> None:
        self.channel = channel
        self.robot_min, self.robot_max = robot_range
        self.offset, self.flip = offset, flip
        if servo_range is None:
            lo = offset - self.robot_max if flip else offset + self.robot_min
            hi = offset - self.robot_min if flip else offset + self.robot_max
        else:
            lo, hi = servo_range
        if lo > hi: lo, hi = hi, lo
        self.servo_min, self.servo_max = lo, hi
        self.min_pulse, self.max_pulse = pulse_range_us
        self.current_coord: Optional[float] = None
        self._last_update = 0.0
        self.default_angle = default_angle

    def _robot_to_servo(self, angle: float) -> float:
        return (self.offset - angle) if self.flip else (self.offset + angle)
    def _servo_to_duty(self, s_angle: float) -> int:
        pulse = self.min_pulse + (s_angle - self.servo_min) / (
            self.servo_max - self.servo_min) * (self.max_pulse - self.min_pulse)
        return _pulse_to_duty(pulse)

    def set_angle(self, robot_angle: float, *, force: bool = False):
        robot_angle = max(self.robot_min, min(self.robot_max, robot_angle))
        now = time.time()
        if not force and self.current_coord is not None:
            if abs(robot_angle - self.current_coord) < ANGLE_EPS: return
            if now - self._last_update < MIN_STEP_TIME:          return
        raw = max(self.servo_min, min(self.servo_max, self._robot_to_servo(robot_angle)))
        if _pca is not None:
            _pca.channels[self.channel].duty_cycle = self._servo_to_duty(raw)
        self.current_coord, self._last_update = robot_angle, now

    def get_angle(self) -> float:
        return self.current_coord if self.current_coord is not None else 0.0
    def stop(self): _pca.channels[self.channel].duty_cycle = 0


def release_all() -> None:
    if _pca is None:
        return
    for _ch in range(16):
        try:
            _pca.channels[_ch].duty_cycle = 0
        except Exception:
            pass


def engage_softly(motor: "ServoMotor", target: float, seconds: float = 2.5) -> None:
    if _pca is None:
        motor.current_coord = target
        return
    burst, gap = 0.02, 0.15
    end = time.time() + seconds
    while time.time() < end:
        motor.set_angle(target, force=True)
        time.sleep(burst)
        _pca.channels[motor.channel].duty_cycle = 0
        time.sleep(gap)
    motor.set_angle(target, force=True)
