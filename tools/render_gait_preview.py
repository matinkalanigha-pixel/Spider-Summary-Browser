#!/usr/bin/env python3
"""Render a geometry-only preview and GIF using the live spider IK module."""
from __future__ import annotations
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from spider_kinematics import (  # noqa: E402
    NLEGS, leg_side_row, hip_local, walking_foothold_xy, leg_joint_points,
)

# Font fallback is intentionally portable.
try:
    FONT = ImageFont.truetype("DejaVuSans.ttf", 20)
    SMALL = ImageFont.truetype("DejaVuSans.ttf", 14)
except OSError:
    FONT = ImageFont.load_default()
    SMALL = ImageFont.load_default()

W, H = 1600, 900
SCALE = 1.65
BODY_W, BODY_H = 34.0, 90.0
GROUPS = ((0, 5, 2, 7), (4, 1, 6, 3))
STAGGER = 0.085
SWING_DURATION = 0.32


def rotate(x, y, angle):
    a = math.radians(angle)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def pxy(point, center):
    return (center[0] + (point[0] - 400) * SCALE,
            center[1] + (point[1] - 340) * SCALE)


def draw_spider(draw, center, phase_time=0.0, group_index=0, body_angle=0.0):
    body = (400.0, 340.0)
    points_by_leg = {}
    group = GROUPS[group_index]
    for i in range(NLEGS):
        side, row = leg_side_row(i)
        hl = hip_local(side, row, BODY_W, 1.0)
        hx, hy = rotate(hl[0], hl[1], body_angle)
        hip = (body[0] + hx, body[1] + hy)
        target = walking_foothold_xy(
            i, body[0], body[1], 0.6, 800.0, 0.0, 700.0,
            None, body_angle, BODY_W, 1.0, 12.0,
        )
        swing_u = None
        foot = target
        color = (62, 72, 84)
        if phase_time >= 0.0 and i in group:
            order = group.index(i)
            local_t = phase_time - order * STAGGER
            if 0.0 <= local_t <= SWING_DURATION:
                swing_u = local_t / SWING_DURATION
                # The stance foot trails the body, then advances and lifts on an arc.
                start = (target[0], target[1] - 36.0)
                eased = swing_u * swing_u * (3.0 - 2.0 * swing_u)
                foot_x = start[0] + (target[0] - start[0]) * eased
                foot_y = start[1] + (target[1] - start[1]) * eased
                lift = math.sin(math.pi * swing_u) * 40.0
                foot = (foot_x, foot_y - lift)
                color = (230, 65, 78)
            elif local_t < 0:
                foot = (target[0], target[1] - 36.0)
        joints = leg_joint_points(hip, foot, side, row, body_angle, swing_u)
        points_by_leg[i] = joints
        screen = [pxy(pt, center) for pt in joints]
        widths = (5, 4, 3.4, 2.8) if row in (0, 3) else (4.5, 3.7, 3.1, 2.6)
        for j in range(4):
            draw.line([screen[j], screen[j + 1]], fill=(0, 0, 0), width=int(widths[j] * 2.0), joint="curve")
            draw.line([screen[j], screen[j + 1]], fill=color, width=max(2, int(widths[j])), joint="curve")
        for j in (1, 2, 3):
            x, y = screen[j]
            r = 5 if j == 2 else 3.8
            draw.ellipse((x-r, y-r, x+r, y+r), fill=(12, 16, 22), outline=(111, 127, 143), width=2)
        x, y = screen[-1]
        r = 4
        draw.ellipse((x-r, y-r, x+r, y+r), fill=color, outline=(160, 176, 190), width=1)

    # Rotated chassis, drawn after legs so the limb roots are visibly attached.
    hw, hh = BODY_W * SCALE / 2, BODY_H * SCALE / 2
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    polygon = []
    for x, y in corners:
        rx, ry = rotate(x, y, body_angle)
        polygon.append((center[0] + rx, center[1] + ry))
    draw.polygon(polygon, fill=(6, 8, 12), outline=(68, 78, 90), width=3)
    sx, sy = rotate(0, 34 * SCALE, body_angle)
    sensor = (center[0] + sx, center[1] + sy)
    sr = 6.0
    draw.ellipse((sensor[0]-sr*2.2, sensor[1]-sr*2.2,
                  sensor[0]+sr*2.2, sensor[1]+sr*2.2), fill=(65, 8, 19))
    draw.ellipse((sensor[0]-sr, sensor[1]-sr,
                  sensor[0]+sr, sensor[1]+sr), fill=(248, 34, 55))
    draw.ellipse((sensor[0]-2, sensor[1]-2,
                  sensor[0]+2, sensor[1]+2), fill=(255, 160, 170))


def render_panel(draw, x0, title, phase_time, group_index, angle):
    center = (x0 + 400, 430)
    draw.text((x0 + 45, 42), title, fill=(199, 211, 223), font=FONT)
    draw.text((x0 + 45, 78), "8 LEGS · REACH-CORRECT IK · BENT KNEES", fill=(103, 121, 139), font=SMALL)
    draw_spider(draw, center, phase_time, group_index, angle)


def main():
    img = Image.new("RGB", (W, H), (5, 8, 12))
    d = ImageDraw.Draw(img)
    d.text((48, 24), "NEXUS-SPIDER v0.39  |  VIDEO-BASED GAIT + REACH-CORRECT JOINTS",
           fill=(210, 220, 230), font=FONT)
    d.line((800, 110, 800, 830), fill=(32, 43, 55), width=2)
    render_panel(d, 0, "STANCE  ·  ALL EIGHT FEET PLANTED", -1.0, 0, 0.0)
    render_panel(d, 800, "MID-SWING  ·  DIAGONAL WAVE + LIFT", 0.34, 0, -7.0)
    d.text((48, 850), "Front and rear pairs project beyond the chassis; middle pairs stay wide and close to them.",
           fill=(105, 123, 141), font=SMALL)
    img.save(ROOT / "GAIT-PREVIEW-v0.39.png")

    frames = []
    # Two complete alternating diagonal waves; the body subtly responds to each load shift.
    timeline = [
        (0, 0.00, 0.0), (0, 0.10, -2.0), (0, 0.20, -4.0),
        (0, 0.30, -6.0), (0, 0.40, -4.0), (0, 0.50, -2.0),
        (1, 0.00, 0.0), (1, 0.10, 2.0), (1, 0.20, 4.0),
        (1, 0.30, 6.0), (1, 0.40, 4.0), (1, 0.50, 2.0),
    ]
    for group_idx, t, angle in timeline:
        frame = Image.new("RGB", (900, 760), (5, 8, 12))
        dr = ImageDraw.Draw(frame)
        dr.text((28, 20), "NEXUS-SPIDER v0.39 · ALTERNATING LEG WAVE", fill=(210, 220, 230), font=SMALL)
        draw_spider(dr, (450, 390), t, group_idx, angle)
        frames.append(frame)
    frames[0].save(ROOT / "GAIT-CYCLE-v0.39.gif", save_all=True,
                   append_images=frames[1:], duration=110, loop=0, optimize=True)


if __name__ == "__main__":
    main()
