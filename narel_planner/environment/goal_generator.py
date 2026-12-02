import math


def valid_goal(room, x, y, margin):
    rx, ry, w, h = (float(room[k]) for k in ('position_x', 'position_y', 'width', 'height'))
    if not (rx + margin <= x <= rx + w - margin and ry + margin <= y <= ry + h - margin):
        return False
    for obj in room.get('objects', []):
        if obj.get('navigable') is True:
            continue
        ox, oy, ow, oh = (float(obj[k]) for k in ('position_x', 'position_y', 'width', 'height'))
        dx = max(abs(x - ox) - ow / 2, 0)
        dy = max(abs(y - oy) - oh / 2, 0)
        if math.hypot(dx, dy) < margin + 1e-9:
            return False
    return True


def generate_goal(room, margin, resolution):
    rx, ry, w, h = (float(room[k]) for k in ('position_x', 'position_y', 'width', 'height'))
    cx, cy = rx + w / 2, ry + h / 2
    if valid_goal(room, cx, cy, margin):
        return {'x': cx, 'y': cy, 'yaw': 0.0, 'frame_id': 'map'}
    candidates = ((cx + i * resolution, cy + j * resolution) for i in range(-math.ceil(w / (2 * resolution)), math.ceil(w / (2 * resolution)) + 1) for j in range(-math.ceil(h / (2 * resolution)), math.ceil(h / (2 * resolution)) + 1))
    best = min(((x, y) for x, y in candidates if valid_goal(room, x, y, margin)), key=lambda p: ((p[0] - cx)**2 + (p[1] - cy)**2, p), default=None)
    if best is None:
        raise ValueError(f'No free sampled goal in {room["name"]}')
    return {'x': best[0], 'y': best[1], 'yaw': 0.0, 'frame_id': 'map'}
