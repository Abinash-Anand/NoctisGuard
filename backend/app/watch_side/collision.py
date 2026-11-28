"""Authoritative swept collision against expanded solids; rendering never decides safety."""
import math

def move_person(start, target, layout):
    if not all(math.isfinite(v) for v in target):
        raise ValueError("position must be finite")
    radius = layout.get("avatarRadiusM", 0.23)
    p = list(start)
    delta = [target[i] - p[i] for i in range(2)]
    for _ in range(3):
        first = None
        for b in layout.get("solids", []):
            entry, end, axis_hit = -math.inf, math.inf, 0
            for i, axis in enumerate(("x", "y")):
                low, high = b[axis] - radius, b[axis] + b["w" if i == 0 else "h"] + radius
                if abs(delta[i]) < 1e-10:
                    if p[i] <= low or p[i] >= high:
                        entry = math.inf
                        break
                    continue
                a, c = (low-p[i])/delta[i], (high-p[i])/delta[i]
                if min(a,c) > entry:
                    entry, axis_hit = min(a,c), i
                end = min(end, max(a,c))
            if entry <= end and 0 <= entry <= 1 and end > 0 and (first is None or entry < first[0]):
                first = (entry, axis_hit)
        if first is None:
            p = [p[i]+delta[i] for i in range(2)]
            break
        t, axis = first
        advance = max(0, t - 1e-7/max(1, math.hypot(*delta)))
        p = [p[i]+delta[i]*advance for i in range(2)]
        delta = [v*(1-t) for v in delta]
        delta[axis] = 0
    return tuple(p)
