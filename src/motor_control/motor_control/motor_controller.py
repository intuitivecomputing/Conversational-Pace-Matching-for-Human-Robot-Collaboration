import time
from collections import deque
from threading import Thread, Lock

import rclpy
from rclpy.node import Node

from motor_control.motor_executor import MotorExecutor
from m_interfaces.srv import SetPose, PlayPoseSequence, ExecutePrimitive
from motor_control.primitives import (
    beat, open_encourage, invite, invite_double, point_arm,
    body_shift, head_tilt, ack_nod, slow_nod, ReturnToNeutral,
    thinking_start
)
import json
import os
import inspect


ROBOT_CFG = {
    "motors": {
        "base_rotation": {"channel": 0,  "range": [-120, 120], "offset": 135, "servo_range": [0, 270]},
        "head_pitch":    {"channel": 2,  "range": [-40, 40],   "offset": 135, "servo_range": [0, 270]},
        "head_yaw":      {"channel": 4,  "range": [-90, 90],   "offset": 135, "servo_range": [0, 270]},
        "arm_left":      {"channel": 8,  "range": [-45, 135],  "offset": 135, "servo_range": [0, 180]},
        "arm_right":     {"channel": 10, "range": [-45, 135],  "offset": 45,  "flip": True,  "servo_range": [0, 180]},
    }
}


def _apply_head_calibration(cfg: dict) -> bool:
    path = "/root/m_ws/src/motor_control/config/head_forward.json"
    try:
        with open(path) as f:
            cal = json.load(f)
        cfg["motors"]["head_pitch"]["offset"] = float(cal["head_pitch_offset"])
        cfg["motors"]["head_yaw"]["offset"] = float(cal["head_yaw_offset"])
        return True
    except FileNotFoundError:
        return False
    except Exception:
        return False


class MotorController(Node):

    def __init__(self):
        super().__init__('motor_controller')
        
        config_path = "/root/m_ws/src/motor_control/config/config.json"
        cfg = ROBOT_CFG
        try:
            with open(config_path, 'r') as f:
                cfg = json.load(f)
                self.get_logger().info(f'Loaded robot config from {config_path}')
        except Exception as e:
            self.get_logger().warn(f'Failed to load config.json, using default ROBOT_CFG: {e}')
        head_calibrated = _apply_head_calibration(cfg)

        self.motor_executor = MotorExecutor(cfg)

        self.declare_parameter("disabled_joints", "base_rotation")
        disabled = [j.strip() for j in
                    str(self.get_parameter("disabled_joints").value).split(",")
                    if j.strip()]
        for joint in disabled:
            servo = self.motor_executor.robot.servos.pop(joint, None)
            if servo is not None:
                try:
                    servo.stop()
                except Exception:
                    pass
        if disabled:
            self.get_logger().info(f"joints DISABLED: {', '.join(disabled)}")

        self.srv_pose = self.create_service(SetPose,          'set_pose',           self._set_pose_cb)
        self.srv_seq  = self.create_service(PlayPoseSequence, 'play_pose_sequence', self._play_seq_cb)
        self.srv_primitive = self.create_service(ExecutePrimitive, 'execute_primitive', self._execute_primitive_cb)

        self.declare_parameter("head_home_on_start", False)
        home_head = bool(self.get_parameter("head_home_on_start").value)
        if head_calibrated and home_head:
            def _head_home():
                try:
                    servos = self.motor_executor.robot.servos
                    hp, hy = servos.get("head_pitch"), servos.get("head_yaw")
                    if hp is None or hy is None:
                        self.get_logger().warn(
                            "head servos absent; skipping home")
                        return
                    deadline = time.time() + 1.5
                    while time.time() < deadline:
                        hp.set_angle(0.0, force=True)
                        hy.set_angle(0.0, force=True)
                        time.sleep(0.05)
                    self.get_logger().info(
                        "head -> calibrated forward position (steady hold)")
                except Exception as exc:
                    self.get_logger().warn(f"head init failed: {exc}")
            Thread(target=_head_home, daemon=True).start()
        elif not head_calibrated:
            self.get_logger().info(
                "head not calibrated; staying put "
                "(run scripts/calibrate_head.py once)")
        else:
            self.get_logger().info(
                "head not homed at startup (head_home_on_start=false) — no "
                "startup slam; run scripts/calibrate_head.py then set "
                "head_home_on_start:=true to re-enable homing")

        self._queue: deque[PlayPoseSequence.Request] = deque()
        self._lock = Lock()
        self._worker = Thread(target=self._run_queue, daemon=True)
        self._worker.start()

        self.primitives = {
            'beat': beat,
            'open_encourage': open_encourage,
            'invite': invite,
            'invite_double': invite_double,
            'point_arm': point_arm,
            'body_shift': body_shift,
            'head_tilt': head_tilt,
            'ack_nod': ack_nod,
            'slow_nod': slow_nod,
            'thinking_start': thinking_start,
            'ReturnToNeutral': ReturnToNeutral,
        }

        self.get_logger().info('Motor Controller ready → services: {set_pose, play_pose_sequence, execute_primitive}')

    def _set_pose_cb(self, request: SetPose.Request, response: SetPose.Response):
        try:
            if len(request.joint_names) != len(request.joint_angles):
                raise ValueError('joint_names and joint_angles length mismatch')

            pose     = dict(zip(request.joint_names, request.joint_angles))
            duration = float(request.duration)
            self.motor_executor.set_pose(pose, duration=duration)
            response.success = True
            response.message = 'Pose command accepted'
        except Exception as e:
            response.success = False
            response.message = str(e)
            self.get_logger().error(f'Failed to set pose: {e}')
        return response

    def _execute_primitive_cb(self, request: ExecutePrimitive.Request, response: ExecutePrimitive.Response):
        try:
            function_name = request.function_name
            param_names = request.param_names
            param_values = request.param_values
            start_at = float(request.start_at)

            if function_name not in self.primitives:
                raise ValueError(f'Unknown primitive function: {function_name}')

            func = self.primitives[function_name]
            
            if len(param_names) != len(param_values):
                raise ValueError('param_names and param_values length mismatch')

            sig = inspect.signature(func)
            expected_params = list(sig.parameters.keys())
            
            kwargs = {'start_at': start_at}
            
            for i, (name, value_str) in enumerate(zip(param_names, param_values)):
                if name not in expected_params:
                    raise ValueError(f'Parameter {name} not expected for function {function_name}')
                
                if name in ['amplitude', 'angle', 'start_at']:
                    kwargs[name] = float(value_str)
                elif name in ['cycles']:
                    kwargs[name] = int(value_str)
                elif name in ['speed']:
                    kwargs[name] = value_str.lower()
                elif name in ['side']:
                    kwargs[name] = value_str.lower()
                else:
                    kwargs[name] = value_str

            self.get_logger().info(f'Executing primitive {function_name} with args: {kwargs}')
            keyframes = func(**kwargs)
            
            if not keyframes:
                raise ValueError(f'Primitive function {function_name} returned empty keyframes')
                
            at_times = []
            durations = []
            all_joint_names = set()
            
            for kf in keyframes:
                all_joint_names.update(kf['pose'].keys())
            
            joint_names = sorted(list(all_joint_names))
            joint_angles = []
            
            for kf in keyframes:
                at_times.append(kf['at'])
                durations.append(kf['duration'])
                
                for joint_name in joint_names:
                    angle = kf['pose'].get(joint_name, 0.0)
                    joint_angles.append(angle)
            
            seq_request = PlayPoseSequence.Request()
            seq_request.at = at_times
            seq_request.duration = durations
            seq_request.joint_names = joint_names
            seq_request.joint_angles = joint_angles
            
            with self._lock:
                self._queue.append(seq_request)
            
            response.success = True
            response.message = f'Primitive {function_name} queued with {len(keyframes)} keyframes'
            self.get_logger().info(f'Queued primitive {function_name} with {len(keyframes)} keyframes')
            
        except Exception as e:
            response.success = False
            response.message = str(e)
            self.get_logger().error(f'Failed to execute primitive {function_name}: {e}')
        
        return response

    def _play_seq_cb(self, request: PlayPoseSequence.Request, response: PlayPoseSequence.Response):
        try:
            N = len(request.at)
            J = len(request.joint_names)
            if N == 0:
                raise ValueError('"at" array must contain at least one element')
            if J == 0:
                raise ValueError('joint_names must not be empty')
            if len(request.duration) != N:
                raise ValueError('duration length must equal at length')
            if len(request.joint_angles) != N * J:
                raise ValueError('joint_angles length must be len(at) * len(joint_names)')

            with self._lock:
                self._queue.append(request)
            response.success = True
            response.message = 'Sequence queued'
            self.get_logger().info(f'Queued sequence with {N} key‑frames')
        except Exception as e:
            response.success = False
            response.message = str(e)
            self.get_logger().warn(f'play_pose_sequence rejected: {e}')
        return response

    def _run_queue(self):
        while rclpy.ok():
            if not self._queue:
                time.sleep(0.01)
                continue

            with self._lock:
                req = self._queue.popleft()

            N = len(req.at)
            J = len(req.joint_names)
            t0 = time.monotonic()

            for i in range(N):
                wait = t0 + req.at[i] - time.monotonic()
                if wait > 0:
                    time.sleep(wait)

                start = i * J
                angles_slice = req.joint_angles[start : start + J]
                pose = {joint: angles_slice[j] for j, joint in enumerate(req.joint_names)}
                duration = req.duration[i]

                self.get_logger().debug(
                    f'Key‑frame {i+1}/{N} – pose {pose} (dur {duration:.2f}s)')
                try:
                    self.motor_executor.set_pose(pose, duration=duration,
                                                 crossfade=0.0)
                except Exception as e:
                    self.get_logger().error(f'MotorExecutor error: {e}')
                    break
            else:
                drain_deadline = t0 + req.at[N - 1] + req.duration[N - 1] + 1.5
                while (time.monotonic() < drain_deadline
                       and self.motor_executor.animator.active()):
                    time.sleep(0.02)
                base = (N - 1) * J
                final_pose = {joint: req.joint_angles[base + j]
                              for j, joint in enumerate(req.joint_names)}
                try:
                    self.motor_executor.settle(final_pose)
                except Exception as e:
                    self.get_logger().warn(f'final-pose settle failed: {e}')


def main(args=None):
    rclpy.init(args=args)
    node = MotorController()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            from .hardware import release_all
            release_all()
        except Exception:
            pass
        node.destroy_node()
        rclpy.shutdown()