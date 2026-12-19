import numpy as np
from sensor_msgs.msg import Image


def bgr8_to_imgmsg(frame: np.ndarray, frame_id: str = "camera") -> Image:
    msg = Image()
    msg.header.frame_id = frame_id
    msg.height, msg.width = frame.shape[:2]
    msg.encoding = "bgr8"
    msg.is_bigendian = 0
    msg.step = msg.width * 3
    msg.data = np.ascontiguousarray(frame).tobytes()
    return msg


def imgmsg_to_bgr8(msg: Image) -> np.ndarray:
    if msg.encoding not in ("bgr8", "rgb8"):
        raise ValueError(f"unsupported encoding {msg.encoding!r}")
    arr = np.frombuffer(bytes(msg.data), dtype=np.uint8)
    arr = arr.reshape(msg.height, msg.step // 3, 3)[:, :msg.width]
    if msg.encoding == "rgb8":
        arr = arr[:, :, ::-1]
    return np.ascontiguousarray(arr)
