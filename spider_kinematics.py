"""Pure-Python 8-leg kinematics and gait geometry for NEXUS-SPIDER.

All points are screen/page coordinates (positive Y points downward).  Keeping
this module free of Qt makes the leg geometry testable on machines without
PySide6 and ensures the preview and live overlay use the same joint solver.
"""
from __future__ import annotations

import math
from typing import Iterable

NLEGS = 8
COXA = 20.5
FEMUR, TIBIA = 76.0, 92.0
OUTER_FEMUR, OUTER_TIBIA = 92.0, 108.0

# Rows on each side are rear -> front.  Their roots are close in two pairs,
# matching the reference silhouette: rear pair, two middle pairs, front pair.
HIP_ROW_Y = (36.0, 20.0, -20.0, -36.0)
COXA_LOCAL_Y = (8.0, 4.5, -4.5, -8.0)
FOOT_SPREAD = (156.0, 166.0, 166.0, 156.0)
FOOT_FORE_AFT = (105.0, 50.0, -50.0, -105.0)
COXA_BEND = (0.46, 0.30, 0.30, 0.46)
ANKLE_FRACTION = (0.70, 0.73, 0.73, 0.70)
ANKLE_BEND = (17.0, 14.0, 14.0, 17.0)
PREFERRED_KNEE_ANGLE = (96.0, 108.0, 108.0, 96.0)


def _rotate(x: float, y: float, angle_degrees: float) -> tuple[float, float]:
    angle = math.radians(angle_degrees)
    c, s = math.cos(angle), math.sin(angle)
    return x * c - y * s, x * s + y * c


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def leg_side_row(index: int) -> tuple[int, int]:
    if not 0 <= index < NLEGS:
        raise IndexError(f"leg index must be 0..7, got {index}")
    return (-1 if index < 4 else 1), index % 4


def hip_local(side: int, row: int, body_width: float = 34.0,
              body_scale: float = 1.0) -> tuple[float, float]:
    """Local body-edge pivot; the same four longitudinal roots on both sides."""
    return side * (body_width * 0.5 - 1.8) * body_scale, HIP_ROW_Y[row] * body_scale


def coxa_world(hip: tuple[float, float], side: int, row: int,
               body_angle: float = 0.0) -> tuple[float, float]:
    """First visible joint just outside the chassis, rotated with the body."""
    ox, oy = _rotate(side * COXA, COXA_LOCAL_Y[row], body_angle)
    return hip[0] + ox, hip[1] + oy


def _link_lengths(row: int) -> tuple[float, float]:
    return (OUTER_FEMUR, OUTER_TIBIA) if row in (0, 3) else (FEMUR, TIBIA)


def _clamp_target_to_reach(origin: tuple[float, float], target: tuple[float, float],
                            row: int) -> tuple[float, float]:
    """Keep the endpoint in a range where the two main links can actually bend."""
    a, b = _link_lengths(row)
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    d = max(1e-6, math.hypot(dx, dy))
    # Leave a small margin at full extension; a fully extended two-link chain
    # looks like a straight rod and loses the jointed spider silhouette.
    minimum = abs(a - b) + 8.0
    maximum = a + b - 10.0
    wanted = max(minimum, min(maximum, d))
    if abs(wanted - d) < 1e-6:
        return target
    scale = wanted / d
    return origin[0] + dx * scale, origin[1] + dy * scale


def walking_foothold_xy(index: int, body_x: float, body_y: float, phase: float,
                        web_width: float, scroll: float, view_height: float,
                        focus_x: float | None = None, body_angle: float = 0.0,
                        body_width: float = 34.0, body_scale: float = 1.0,
                        foot_margin: float = 10.0) -> tuple[float, float]:
    """Return an open, reachable foot position in page coordinates.

    The outer front/rear pairs project beyond the chassis ends.  The two
    middle pairs sit closer to their neighbouring outer pair while retaining
    a wide lateral stance.  The result is clamped to the actual link reach.
    """
    side, row = leg_side_row(index)
    probe = math.sin(phase * 0.45 - 0.6) * min(30.0, web_width * 0.055)
    focus_bias = (max(-24.0, min(24.0, (focus_x - body_x) * 0.14))
                  if focus_x is not None else 0.0)
    local_x = side * (FOOT_SPREAD[row] + probe * 0.10) + focus_bias * 0.08
    local_y = FOOT_FORE_AFT[row] + math.sin(phase * 0.31 + row * 0.8) * 3.0
    rx, ry = _rotate(local_x, local_y, body_angle)
    tx, ty = body_x + rx, body_y + ry

    right = max(foot_margin, web_width - foot_margin)
    top = max(foot_margin, scroll + foot_margin)
    bottom = max(top, scroll + view_height - foot_margin)
    tx = max(foot_margin, min(tx, right))
    ty = max(top, min(ty, bottom))

    # Match the live renderer's scaled body pivots and unscaled articulated coxa.
    hlocal = hip_local(side, row, body_width, body_scale)
    hrot = _rotate(hlocal[0], hlocal[1], body_angle)
    hip = body_x + hrot[0], body_y + hrot[1]
    cx, cy = coxa_world(hip, side, row, body_angle)
    tx, ty = _clamp_target_to_reach((cx, cy), (tx, ty), row)
    return tx, ty


def _solve_knee(coxa: tuple[float, float], foot: tuple[float, float],
                side: int, row: int, swing_progress: float | None = None
                ) -> tuple[float, float]:
    """Two-link inverse kinematics with an outward and slightly fore/aft knee."""
    dx, dy = foot[0] - coxa[0], foot[1] - coxa[1]
    d = max(1e-6, math.hypot(dx, dy))
    femur, tibia = _link_lengths(row)
    min_d = abs(femur - tibia) + 8.0
    max_d = femur + tibia - 10.0
    d = max(min_d, min(max_d, d))
    base = math.atan2(dy, dx)
    cosine = (femur * femur + d * d - tibia * tibia) / (2.0 * femur * d)
    offset = math.acos(max(-1.0, min(1.0, cosine)))
    candidates = [
        (coxa[0] + femur * math.cos(base + sign * offset),
         coxa[1] + femur * math.sin(base + sign * offset))
        for sign in (1.0, -1.0)
    ]
    fore_aft = 1.0 if row < 2 else -1.0
    bias = COXA_BEND[row]
    # Sideways spread is dominant; the secondary bias gives the front and rear
    # pairs a slight fore/aft elbow direction like the reference animation.
    knee = max(candidates, key=lambda p:
               side * (p[0] - coxa[0]) + fore_aft * bias * (p[1] - coxa[1]))

    # A small extra outward fold during the air phase is visual flex, not a
    # substitute for reach-correct IK.  The main bend remains present in stance.
    if swing_progress is not None:
        u = max(0.0, min(1.0, swing_progress))
        flex = math.sin(math.pi * u) * 5.0
        nx, ny = -dy / d, dx / d
        if side * nx < 0:
            nx, ny = -nx, -ny
        knee = knee[0] + nx * flex, knee[1] + ny * flex
    return knee


def leg_joint_points(hip: tuple[float, float], foot: tuple[float, float],
                     side: int, row: int = 0, body_angle: float = 0.0,
                     swing_progress: float | None = None
                     ) -> list[tuple[float, float]]:
    """Return hip, coxa, knee, ankle/tarsus and foot-tip points."""
    coxa = coxa_world(hip, side, row, body_angle)
    knee = _solve_knee(coxa, foot, side, row, swing_progress)

    dx, dy = foot[0] - knee[0], foot[1] - knee[1]
    length = max(1.0, math.hypot(dx, dy))
    nx, ny = -dy / length, dx / length
    fore_aft = 1.0 if row < 2 else -1.0
    # Select the bend direction that opens the distal segment away from the
    # body and toward that leg's fore/aft side; apply it consistently to all 8.
    direction_score = side * nx + 0.18 * fore_aft * ny
    if direction_score < 0:
        nx, ny = -nx, -ny
    u = 0.0 if swing_progress is None else max(0.0, min(1.0, swing_progress))
    swing = math.sin(math.pi * u)
    ankle_fraction = ANKLE_FRACTION[row]
    ankle_bend = ANKLE_BEND[row] + 7.0 * swing
    ankle = (knee[0] + dx * ankle_fraction + nx * ankle_bend,
             knee[1] + dy * ankle_fraction + ny * ankle_bend)
    return [hip, coxa, knee, ankle, foot]


def joint_angle(a: tuple[float, float], vertex: tuple[float, float],
                c: tuple[float, float]) -> float:
    """Unsigned interior angle a-vertex-c in degrees."""
    ax, ay = a[0] - vertex[0], a[1] - vertex[1]
    cx, cy = c[0] - vertex[0], c[1] - vertex[1]
    denom = max(1e-9, math.hypot(ax, ay) * math.hypot(cx, cy))
    dot = max(-1.0, min(1.0, (ax * cx + ay * cy) / denom))
    return math.degrees(math.acos(dot))
