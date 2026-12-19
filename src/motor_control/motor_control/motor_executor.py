from .robot import Robot
from .animator import RobotAnimator
from .timeline import Timeline

class MotorExecutor:
    def __init__(self, config: dict):
        self.robot = Robot(config)
        self.animator = RobotAnimator(self.robot)

    def set_pose(self, pose: dict, duration: float = 1.0, crossfade: float = 0.3):
        timeline = Timeline()
        timeline.add_keyframe(at=0.0, pose=pose, duration=1.0)
        self.animator.play_timeline(timeline, duration=duration,
                                    crossfade=crossfade)

    def settle(self, pose: dict, dps: float = 30.0):
        import time as _time
        for motor, target in pose.items():
            servo = self.robot.servos.get(motor)
            if servo is None:
                continue
            current = servo.get_angle()
            delta = abs(float(target) - current)
            if delta <= 3.0:
                servo.set_angle(float(target), force=True)
                continue
            steps = max(1, int(delta / dps / 0.02))
            for k in range(1, steps + 1):
                servo.set_angle(current + (float(target) - current) * k / steps,
                                force=True)
                _time.sleep(0.02)