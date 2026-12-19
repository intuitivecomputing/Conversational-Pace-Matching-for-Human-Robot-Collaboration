from __future__ import annotations


def stamped_pcm(msg_cls, dim_cls, raw: bytes, epoch: int):
    msg = msg_cls()
    dim = dim_cls()
    dim.label = f"epoch:{int(epoch)}"
    dim.size = len(raw)
    dim.stride = 1
    msg.layout.dim = [dim]
    msg.data = list(raw)
    return msg


def epoch_label(epoch: int) -> str:
    return f"epoch:{int(epoch)}"


def parse_epoch_label(label: str):
    if not label or not label.startswith("epoch:"):
        return None
    try:
        return int(label.split(":", 1)[1])
    except ValueError:
        return None
