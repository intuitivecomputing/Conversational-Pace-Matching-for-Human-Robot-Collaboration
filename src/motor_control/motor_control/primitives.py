from typing import List, Dict
import random


def _clamp(val: float, min_val: float, max_val: float) -> float:
    return max(min_val, min(max_val, val))

HEAD_YAW_MIN, HEAD_YAW_MAX = -90.0, 90.0
HEAD_PITCH_MIN, HEAD_PITCH_MAX = -40.0, 40.0
ARM_MIN, ARM_MAX = -45.0, 135.0
BASE_ROT_MIN, BASE_ROT_MAX = -120.0, 120.0

HEAD_RETURN_DPS = 15.0
ARM_RETURN_DPS = 60.0
BASE_RETURN_DPS = 30.0


def _return_dur(degrees: float, dps: float, floor: float = 0.5) -> float:
    return max(floor, abs(float(degrees)) / dps)


def beat(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    arm = random.choice(["arm_left", "arm_right"])
    
    num_pulses = random.randint(1, 2)
    
    neutral_angle = 0.0
    pulse_angle = _clamp(60.0, ARM_MIN, ARM_MAX)
    seg_duration = 0.5
    final_return_duration = _return_dur(pulse_angle, ARM_RETURN_DPS)

    for i in range(num_pulses):
        stages.append({
            "at": t,
            "pose": {arm: float(pulse_angle)},
            "duration": float(seg_duration),
        })
        t += seg_duration

        back_dur = final_return_duration if i == num_pulses - 1 else seg_duration
        stages.append({
            "at": t,
            "pose": {arm: float(neutral_angle)},
            "duration": float(back_dur),
        })
        t += back_dur

    return stages


def open_encourage(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    neutral_angle = 0.0
    open_angle = _clamp(random.uniform(90.0, 110.0), ARM_MIN, ARM_MAX)

    move_duration = 1.0
    return_duration = _return_dur(open_angle, ARM_RETURN_DPS)
    hold_duration = random.uniform(0.4, 0.6)
    
    stages.append({
        "at": t,
        "pose": {"arm_left": float(open_angle), "arm_right": float(open_angle)},
        "duration": float(move_duration),
    })
    t += move_duration
    
    stages.append({
        "at": t,
        "pose": {"arm_left": float(open_angle), "arm_right": float(open_angle)},
        "duration": float(hold_duration),
    })
    t += hold_duration
    
    stages.append({
        "at": t,
        "pose": {"arm_left": float(neutral_angle), "arm_right": float(neutral_angle)},
        "duration": float(return_duration),
    })
    t += return_duration

    return stages


def invite(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    arm = random.choice(["arm_left", "arm_right"])
    
    neutral_angle = 0.0
    invite_angle = _clamp(random.uniform(50.0, 60.0), ARM_MIN, ARM_MAX)

    move_out_duration = random.uniform(0.6, 0.8)
    move_back_duration = _return_dur(invite_angle, ARM_RETURN_DPS)
    
    stages.append({
        "at": t,
        "pose": {arm: float(invite_angle)},
        "duration": float(move_out_duration),
    })
    t += move_out_duration
    
    stages.append({
        "at": t,
        "pose": {arm: float(neutral_angle)},
        "duration": float(move_back_duration),
    })
    t += move_back_duration
    
    return stages


def invite_double(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    neutral_angle = 0.0
    invite_angle = _clamp(55.0, ARM_MIN, ARM_MAX)

    move_out_duration = random.uniform(0.6, 0.8)
    move_back_duration = _return_dur(invite_angle, ARM_RETURN_DPS)
    
    stages.append({
        "at": t,
        "pose": {"arm_left": float(invite_angle), "arm_right": float(invite_angle)},
        "duration": float(move_out_duration),
    })
    t += move_out_duration
    
    stages.append({
        "at": t,
        "pose": {"arm_left": float(neutral_angle), "arm_right": float(neutral_angle)},
        "duration": float(move_back_duration),
    })
    t += move_back_duration
    
    return stages


def point_arm(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    arm = random.choice(["arm_left", "arm_right"])
    
    neutral_angle = 0.0
    point_angle = _clamp(random.uniform(80.0, 90.0), ARM_MIN, ARM_MAX)

    move_out_duration = random.uniform(0.8, 1.0)
    move_back_duration = _return_dur(point_angle, ARM_RETURN_DPS)
    
    stages.append({
        "at": t,
        "pose": {arm: float(point_angle)},
        "duration": float(move_out_duration),
    })
    t += move_out_duration
    
    stages.append({
        "at": t,
        "pose": {arm: float(neutral_angle)},
        "duration": float(move_back_duration),
    })
    t += move_back_duration
    
    return stages


def body_shift(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    neutral_angle = 0.0
    shift_angle = _clamp(random.uniform(15.0, 25.0) * random.choice([-1, 1]), BASE_ROT_MIN, BASE_ROT_MAX)

    move_duration = random.uniform(0.7, 0.9)
    hold_duration = random.uniform(0.5, 0.8)
    return_duration = _return_dur(shift_angle, BASE_RETURN_DPS)
    
    stages.append({
        "at": t,
        "pose": {"base_rotation": float(shift_angle)},
        "duration": float(move_duration),
    })
    t += move_duration
    
    stages.append({
        "at": t,
        "pose": {"base_rotation": float(shift_angle)},
        "duration": float(hold_duration),
    })
    t += hold_duration
    
    stages.append({
        "at": t,
        "pose": {"base_rotation": float(neutral_angle)},
        "duration": float(return_duration),
    })
    t += return_duration
    
    return stages


def head_tilt(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    neutral_yaw = 0.0
    neutral_pitch = 0.0
    
    tilt_yaw = _clamp(random.uniform(15.0, 20.0) * random.choice([-1, 1]), HEAD_YAW_MIN, HEAD_YAW_MAX)
    tilt_pitch = _clamp(random.uniform(10.0, 15.0) * random.choice([-1, 1]), HEAD_PITCH_MIN, HEAD_PITCH_MAX)

    move_duration = random.uniform(0.8, 1.0)
    return_duration = _return_dur(max(abs(tilt_yaw), abs(tilt_pitch)),
                                  HEAD_RETURN_DPS)
    
    stages.append({
        "at": t,
        "pose": {"head_yaw": float(tilt_yaw), "head_pitch": float(tilt_pitch)},
        "duration": float(move_duration),
    })
    t += move_duration
    
    stages.append({
        "at": t,
        "pose": {"head_yaw": float(neutral_yaw), "head_pitch": float(neutral_pitch)},
        "duration": float(return_duration),
    })
    t += return_duration
    
    return stages


def ack_nod(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    neutral_angle = 0.0
    down_angle = _clamp(-random.uniform(15.0, 18.0), HEAD_PITCH_MIN, HEAD_PITCH_MAX)

    seg_duration = random.uniform(0.4, 0.6)
    cycles = 2

    for i in range(cycles):
        stages.append({
            "at": t,
            "pose": {"head_pitch": float(down_angle)},
            "duration": float(seg_duration),
        })
        t += seg_duration

        up_dur = (_return_dur(down_angle, HEAD_RETURN_DPS)
                  if i == cycles - 1 else seg_duration)
        stages.append({
            "at": t,
            "pose": {"head_pitch": float(neutral_angle)},
            "duration": float(up_dur),
        })
        t += up_dur

    last_pose = stages[-1].get("pose", {}) if stages else {}
    last_pitch = float(last_pose.get("head_pitch", neutral_angle))
    if abs(last_pitch - neutral_angle) > 1e-6:
        return_dur = float(random.uniform(0.1, 0.25))
        stages.append({
            "at": t,
            "pose": {"head_pitch": float(neutral_angle)},
            "duration": return_dur,
        })
        t += return_dur

    return stages


def slow_nod(start_at: float = 0.0) -> List[Dict]:
    stages: List[Dict] = []
    t = float(start_at)
    
    neutral_angle = 0.0
    down_angle = _clamp(-random.uniform(15.0, 18.0), HEAD_PITCH_MIN, HEAD_PITCH_MAX)

    seg_duration = random.uniform(0.8, 1.0)
    up_duration = _return_dur(down_angle, HEAD_RETURN_DPS)

    stages.append({
        "at": t,
        "pose": {"head_pitch": float(down_angle)},
        "duration": float(seg_duration),
    })
    t += seg_duration

    stages.append({
        "at": t,
        "pose": {"head_pitch": float(neutral_angle)},
        "duration": float(up_duration),
    })
    t += up_duration

    return stages


def ReturnToNeutral(start_at: float = 0.0) -> List[Dict]:
    neutral_pose = {
        "head_yaw": 0.0,
        "head_pitch": 0.0,
        "base_rotation": 0.0,
        "arm_left": 0.0,
        "arm_right": 0.0,
    }

    return [
        {
            "at": float(start_at),
            "pose": neutral_pose,
            "duration": 1.0,
        }
    ]


def thinking_start(start_at: float = 0.0) -> List[Dict]:
    tilt_yaw = _clamp(18.0 * random.choice([-1, 1]), HEAD_YAW_MIN, HEAD_YAW_MAX)
    tilt_pitch = _clamp(15.0, HEAD_PITCH_MIN, HEAD_PITCH_MAX)

    return [
        {
            "at": float(start_at),
            "pose": {"head_yaw": float(tilt_yaw), "head_pitch": float(tilt_pitch)},
            "duration": 1.0,
        }
    ]
