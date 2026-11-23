# Adapted from SpriteKiln v0.4.0 (17ae0ea8), Copyright 2026 Lucas Ramos.
# See ../SPRITEKILN-LICENSE.txt.
"""Cycle and key-pose sampling for cutout motion channels."""
import numpy as np

from .expressions import ExprError, evaluate


EASE = {
    'linear': lambda x: x,
    'in': lambda x: x * x,
    'out': lambda x: 1 - (1 - x) ** 2,
    'inout': lambda x: x * x * (3 - 2 * x),
}


def _interp(a, b, t):
    try:
        return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t
    except (TypeError, ValueError):
        return a if t < 0.5 else b


def _eval(v, env, where):
    try:
        return evaluate(v, env)
    except ExprError as e:
        raise ExprError(f'{where}: {e}') from None


def sample_motion(animation, channels, *, direction, yaw):
    """Evaluate SpriteKiln cycles or key poses against a 2D cutout channel declaration."""
    A = animation
    name = 'motion'
    base = {k: 0.0 for k in channels}
    base.update(p=0.0, t=0.0, f=0, n=1, yaw=yaw, dir=direction)
    out = []
    if 'keys' in A:
        if 'channels' in A:
            raise ValueError("choose a channel cycle or key poses")
        keys = A['keys']
        n_keys = len(keys)
        poses = []
        prev = dict(base)
        for i, k in enumerate(keys):
            env = dict(prev if k.get('carry', A.get('carry', False)) else base)
            env.update(p=i / n_keys * 2 * np.pi, t=i / max(n_keys - 1, 1), f=i, n=n_keys)
            for ch, v in (k.get('set') or {}).items():
                where = f'animations.{name}.keys[{i}].set.{ch}'
                if ch not in channels:
                    raise ValueError(f'{where}: unknown channel "{ch}" (declare it under channels:)')
                env[ch] = _eval(v, env, where)
            poses.append((env, int(k.get('ms', A.get('ms', 100))), k.get('event')))
            prev = env
        loop = A.get('loop', False)
        for i, (env, ms, ev) in enumerate(poses):
            out.append((env, ms, event_list(ev)))
            tw = int(keys[i].get('tween', 0))
            if tw and (i + 1 < len(poses) or loop):
                nxt = poses[(i + 1) % len(poses)][0]
                if i + 1 == len(poses):  # the loop's way back to key 0: phase and counters keep going forward
                    nxt = dict(nxt, p=2 * np.pi, t=1 + 1 / max(n_keys - 1, 1), f=n_keys)
                ease = EASE[keys[i].get('ease', 'inout')]
                tms = int(keys[i].get('tween_ms', max(ms // (tw + 1), 40)))
                for j in range(1, tw + 1):
                    x = ease(j / (tw + 1))
                    e = {c: _interp(env[c], nxt[c], x) if c in nxt else env[c] for c in env}
                    out.append((e, tms, []))
        return out
    n = int(A.get('frames', 8))
    ms = A.get('ms', 100)
    if isinstance(ms, list) and len(ms) != n:
        raise ValueError("frame duration list must match the sample count")
    events = {int(k): v for k, v in (A.get('events') or {}).items()}  # keys may be written "0"
    for i in range(n):
        env = dict(base)
        env.update(p=i / n * 2 * np.pi, t=i / n, f=i, n=n)
        for ch, v in (A.get('channels') or {}).items():
            where = f'animations.{name}.channels.{ch}'
            if ch not in channels:
                raise ValueError(f'{where}: unknown channel "{ch}" (declare it under top-level channels:)')
            env[ch] = _eval(v, env, where)
        d = (
            ms[i]
            if isinstance(ms, list)
            else int(_eval(ms, env, f'animations.{name}.ms'))
            if isinstance(ms, str)
            else int(ms)
        )
        out.append((env, int(d), event_list(events.get(i))))
    return out


def event_list(ev):
    """`hit`, [hit, shake] or nothing -> a list of event names."""
    if not ev:
        return []
    return [str(e) for e in ev] if isinstance(ev, (list, tuple)) else [str(ev)]
