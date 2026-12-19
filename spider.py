#!/usr/bin/env python3
"""
NEXUS SPIDER v0.39 — Video-Matched Reach-Correct Spider Gait

1. Type a URL and press Enter: the real site is rendered in the centre view.
2. The spider appears in the middle and walks from the top of the view to the bottom,
   scrolling the page step by step. Its eight legs walk while separate web shots reach
   nearby words;
   each grabbed piece flies to the GRABBED column beside the page.
3. When the walk ends, the spider summarises what it grabbed and saves the summary
   (file in reader_results/ and clipboard).

Requires: PySide6 with PySide6-Addons (QtWebEngine), requests.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import requests
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, QUrl, QThread, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QFont, QRadialGradient, QPalette
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QTextBrowser, QSizePolicy,
)
from PySide6.QtWebEngineWidgets import QWebEngineView

import reader_spider as rs
from spider_kinematics import (
    COXA, FEMUR, TIBIA, OUTER_FEMUR, OUTER_TIBIA, HIP_ROW_Y,
    leg_joint_points, walking_foothold_xy,
)

BG = "#05080c"
PANEL = "#070b10"
EDGE = "#1a2430"
TXT = "#c9d1da"
MUTED = "#5f6e7d"
RED = QColor(235, 55, 55)
INPUT_CSS = "background:#0b1118; color:#dfe7ef; border:1px solid #1a2430; padding:5px 8px;"
BTN_CSS = ("QPushButton{background:#0b1118;color:#c9d1da;border:1px solid #1a2430;padding:5px 10px;}"
           "QPushButton:hover{background:#15202c;}")
NLEGS = 8
GUT = 230             # gutter where grabbed text stacks
CHIP_H = 40
MAX_CHIPS = 9
REACH = 320           # how far (px) a leg can reach from the body

# JavaScript: visible words, with page coordinates, in top-to-bottom order.
EXTRACT_JS = r"""
(() => {
  const out = [], keys = new Set(), contextCache = new WeakMap();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const parent = node.parentElement;
      if (!parent || !node.nodeValue.trim()
          || parent.closest('script,style,noscript,svg,canvas,textarea,input,button,select,[aria-hidden="true"]')) {
        return NodeFilter.FILTER_REJECT;
      }
      const style = getComputedStyle(parent);
      return style.display === 'none' || style.visibility === 'hidden'
        ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
    }
  });
  let node;
  while ((node = walker.nextNode())) {
    for (const match of node.nodeValue.matchAll(/\S+/g)) {
      const word = match[0].replace(/^[^\p{L}\p{N}$€£%]+|[^\p{L}\p{N}$€£%]+$/gu, '');
      if (!word) continue;
      const range = document.createRange();
      range.setStart(node, match.index);
      range.setEnd(node, match.index + match[0].length);
      const r = range.getBoundingClientRect();
      if (r.width < 2 || r.height < 5) continue;
      const key = word + '|' + Math.round(r.left) + '|' + Math.round(r.top);
      if (keys.has(key)) continue;
      keys.add(key);
      const parent = node.parentElement;
      const block = parent.closest('p,li,blockquote,h1,h2,h3,h4,td,th') || parent;
      let context = contextCache.get(block);
      if (context === undefined) {
        context = (block.innerText || block.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 500);
        contextCache.set(block, context);
      }
      const br = block.getBoundingClientRect();
      out.push({ x: r.left + r.width / 2, y: r.top + window.scrollY + r.height / 2,
                 text: word, head: !!parent.closest('h1,h2,h3,h4'), context,
                 groupY: br.top + window.scrollY });
    }
  }
  out.sort((a, b) => a.y - b.y);
  return JSON.stringify({ targets: out,
           text: document.body ? document.body.innerText : '',
           title: document.title,
           pageHeight: document.documentElement.scrollHeight,
           viewH: window.innerHeight });
})()
"""


# Video-matched narrow vertical black chassis; footprint matches v0.30.
BODY_WIDTH = 34.0
BODY_HEIGHT = 90.0
BODY_GLOW_RADIUS = 43.0
BODY_SENSOR_Y = 34.0
BODY_SENSOR_RADIUS = 3.4
# Black mechanical chassis with a single red central sensor.
BODY_FILL = QColor(7, 9, 13)
BODY_EDGE = QColor(42, 48, 57)
BODY_GLOW = QColor(255, 24, 48, 14)
BODY_HINGE = QColor(49, 57, 67)
BODY_HINGE_CORE = QColor(5, 7, 10)
SENSOR_RED = QColor(255, 28, 52)
SENSOR_GLOW = QColor(255, 18, 42, 150)
LEG_COLOR = QColor(34, 40, 48)
LEG_SWING_COLOR = QColor(62, 70, 81)
LEG_JOINT_COLOR = QColor(10, 13, 18)
LEG_JOINT_EDGE = QColor(56, 64, 74)
LEG_REACH = COXA + OUTER_FEMUR + OUTER_TIBIA - 8
WEB_SHOT_DISTANCE = 82.0
WEB_SHOT_COLOR = QColor(70, 220, 245, 190)
FOOT_MARGIN = 10.0


def clamp_walk_target(x: float, y: float, web_width: float, scroll: float,
                      view_height: float) -> tuple[float, float]:
    """Keep planted foot destinations inside the visible web viewport."""
    right = max(FOOT_MARGIN, web_width - FOOT_MARGIN)
    bottom = max(scroll + FOOT_MARGIN, scroll + view_height - FOOT_MARGIN)
    return max(FOOT_MARGIN, min(x, right)), max(scroll + FOOT_MARGIN, min(y, bottom))


def outside_web_frame(x: float, y: float, web_width: float, scroll: float,
                      view_height: float) -> bool:
    screen_y = y - scroll
    right = max(FOOT_MARGIN, web_width - FOOT_MARGIN)
    bottom = max(FOOT_MARGIN, view_height - FOOT_MARGIN)
    return (x < FOOT_MARGIN or x > right
            or screen_y < FOOT_MARGIN or screen_y > bottom)


def clamp_screen_point(point: QPointF, web_width: float, view_height: float) -> QPointF:
    right = max(FOOT_MARGIN, web_width - FOOT_MARGIN)
    bottom = max(FOOT_MARGIN, view_height - FOOT_MARGIN)
    return QPointF(max(FOOT_MARGIN, min(point.x(), right)),
                   max(FOOT_MARGIN, min(point.y(), bottom)))


def body_sway(phase: float, web_width: float) -> float:
    room = max(0.0, web_width / 2 - 145.0 - FOOT_MARGIN)
    amplitude = min(95.0, web_width * 0.18, room)
    return math.sin(phase * 0.30) * min(28.0, amplitude * 0.32)


def spider_body_scale(view_height: float) -> float:
    """Keep the compact video-sized chassis proportional to the viewport."""
    return max(0.68, min(1.08, view_height / 900.0))


def walking_foothold(index: int, body_x: float, body_y: float, phase: float,
                     web_width: float, scroll: float, view_height: float,
                     focus_x: float | None = None,
                     body_angle: float = 0.0) -> QPointF:
    """Return a reachable, wide foot placement matching the video silhouette."""
    x, y = walking_foothold_xy(
        index, body_x, body_y, phase, web_width, scroll, view_height,
        focus_x, body_angle, BODY_WIDTH, spider_body_scale(view_height), FOOT_MARGIN,
    )
    return QPointF(x, y)


IMPORTANT_TERMS = (
    "revenue", "earnings", "profit", "loss", "price", "market", "risk", "result",
    "growth", "sales", "forecast", "guidance", "support", "resistance", "trend",
    "summary", "conclusion", "important", "key", "analysis", "abstract", "findings",
    "methodology", "research", "evidence", "data", "cause", "result",
    "revenue", "profit", "loss", "price", "market", "risk", "growth", "sales", "trend",
    "result", "summary", "important", "analysis", "cause", "reason", "statistics", "finding",
    "research", "method", "data", "abstract", "introduction", "results", "conclusion",
    "comparison", "feature", "advantages", "disadvantages", "goal", "source", "percent",
)


def context_importance_bonus(context: str) -> float:
    """Compute paragraph-level relevance once per distinct text block."""
    block = (context or "").casefold()
    context_hits = sum(1 for term in IMPORTANT_TERMS if term in block)
    bonus = min(2.0, context_hits * 0.42)
    if re.search(r"\d|[%$€£]", block):
        bonus += 0.35
    return bonus


def target_importance(text: str, heading: bool = False, context: str = "",
                      *, context_bonus: float | None = None) -> float:
    """Estimate value from both the word and its containing text block."""
    word = text.casefold().strip(".,:;!?()[]{}\"'«»")
    score = 1.0
    if heading:
        score += 3.2
    if re.search(r"\d|[%$€£]", word):
        score += 1.7
    if word in IMPORTANT_TERMS:
        score += 1.5
    # A cached paragraph bonus avoids scoring the same block for every word.
    score += context_importance_bonus(context) if context_bonus is None else context_bonus
    if len(word) >= 8:
        score += 0.25
    return score


def approach(current: float, target: float, step: float) -> float:
    return current + max(-step, min(step, target - current))


def smootherstep(value: float) -> float:
    """Quintic easing: zero velocity and acceleration at both step endpoints."""
    x = max(0.0, min(1.0, value))
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def leg_joints(hip: QPointF, foot: QPointF, side: int, row: int = 0,
               body_angle: float = 0.0,
               swing_progress: float | None = None) -> list[QPointF]:
    """Qt adapter for the shared, reach-correct 8-leg IK solver."""
    points = leg_joint_points(
        (hip.x(), hip.y()), (foot.x(), foot.y()), side, row,
        body_angle, swing_progress,
    )
    return [QPointF(x, y) for x, y in points]


def fig_color(text: str) -> QColor:
    if "%" in text:
        return QColor(60, 230, 140)
    if text.startswith(("(", "-", "–")):
        return QColor(255, 80, 90)
    if text.startswith(("$", "€", "£")):
        return QColor(255, 210, 70)
    return QColor(90, 220, 255)


# ─────────────────────────────────────────────────────────────
# Spider overlay: drawn on top of the web view and the gutter
# ─────────────────────────────────────────────────────────────

@dataclass
class Target:
    x: float
    y: float          # page coordinates (scroll offset 0)
    text: str
    head: bool
    context: str = ""
    group_y: float | None = None
    done: bool = False
    claimed: bool = False


@dataclass
class Chip:
    src: QPointF      # screen position where it was grabbed
    text: str
    color: QColor
    t: float = 0.0
    landed: bool = False


@dataclass
class WebShot:
    start: QPointF    # page coordinates of the leg tip
    target: int
    progress: float = 0.0


def focus_score(target: Target, body_x: float, body_y: float, scroll: float,
                view_height: float, reach: float) -> float:
    if target.done or target.claimed or not 0 <= target.y - scroll <= view_height:
        return 0.0
    distance = math.hypot(target.x - body_x, target.y - body_y)
    if distance > reach:
        return 0.0
    # Prefer headings, figures and meaningful terms, but do not let a distant
    # heading monopolise attention when useful nearby material is available.
    importance = target_importance(target.text, target.head, target.context)
    vertical = target.y - body_y
    ahead_bonus = 1.12 if vertical >= -35 else 0.82
    return importance * ahead_bonus / (1.0 + distance / reach)


class SpiderOverlay(QWidget):
    """Transparent layer over the stage. Draws a robot spider that walks down the page.

    Gait: two alternating diagonal tetrapods with a rear-to-front travelling
    wave. Foot targets stay inside the two-link IK reach, so every leg keeps a
    visible bend in stance and swing instead of stretching into a straight rod.
    World positions are page coordinates, so planted feet stay on the page while it scrolls.
    """

    REACH = 300.0          # how far a leg can reach from the body (px)
    GRACE_TICKS = 30 * 4       # after the bottom is reached, legs get 4 s to finish
    STEP_DIST = 28.0       # short stance distance gives the legs a continuous crawl
    BASE_SCAN_SPEED = 2.5   # page pixels per 30 ms tick (~75 px/s at 1x: brisk, like the video)
    FOCUS_SCAN_FACTOR = 0.88  # preserve reading pace while inspecting useful content
    FOCUS_HOLD_THRESHOLD = 5.0
    FOCUS_HOLD_TICKS = 18       # sniff a valuable point for about 0.5 s before moving on
    SNIFF_SCAN_FACTOR = 0.10    # almost stopped while sniffing
    FOCUS_CENTER_SPEED = 2.65   # responsive, eased attention shifts
    BODY_STEER_SPEED = 2.15
    # Alternating diagonal tetrapods, ordered as a travelling wave from rear
    # toward the front. Four feet move in sequence while the other four remain
    # planted; the opposite diagonal then takes over.
    GAIT_GROUPS = ((0, 5, 2, 7), (4, 1, 6, 3))
    GAIT_STAGGER = 0.085      # seconds between successive legs in the same diagonal group

    def __init__(self, stage: QWidget):
        super().__init__(stage)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.targets: list[Target] = []
        self.target_ys: list[float] = []
        self.target_importance: list[float] = []
        self.target_score_by_id: dict[int, float] = {}
        self.scroll = 0.0
        self.page_h = 0.0
        self.view_h = 600.0
        self.active = False
        self.at_end = False
        self.paused = False
        self.speed = 1.0
        self.phase = 0.0
        self.body_base = 0.30 * 600.0      # initial screen-space body position
        self.body_y = self.body_base        # screen y of the body inside the view
        self.walk_speed = self.BASE_SCAN_SPEED
        self.focus_strength = 0.0
        self.focus_x_smooth = None
        self.focus_y_smooth = None
        self.finished_once = False
        self.grace = 0
        self.body_x = 0.0
        self.hold = 0.0                    # short pause while inspecting a strong point
        self.focus_hold = 0
        self.last_focus_key = None
        self.focus_memory: set[str] = set()
        self.last_body_x = 0.0
        self.body_angle = 0.0          # degrees; positive rotates clockwise in Qt's screen coordinates
        self.last_lateral_step = 0.0   # used to add a small inertial bank during direction changes
        # legs: world position is in page coordinates
        self.world = [QPointF(0, 0)] * NLEGS
        self.mode = ["stance"] * NLEGS     # "stance" or "swing"
        self.swing_from = [QPointF(0, 0)] * NLEGS
        self.swing_to = [QPointF(0, 0)] * NLEGS
        self.swing_p = [0.0] * NLEGS
        self.swing_len = [0.0] * NLEGS
        self.swing_lift = [0.0] * NLEGS
        self.leg_hold = [0.0] * NLEGS
        self.gait_group_index = 0
        self.gait_group_started = False
        self.swing_delay = [0.0] * NLEGS
        self.max_swing = 4                 # four legs move, four remain as stable supports
        self.focus_target: Target | None = None
        self.chips: list[Chip] = []
        self.grabbed: list[str] = []
        self.web_shots: list[WebShot] = []
        self.walk_finished = None
        self.want_scroll = None
        self.on_grab = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(30)

    # ── geometry ─────────────────────────────────────────
    def web_w(self) -> float:
        return self.width() - GUT

    def gutter_left(self) -> float:
        return self.width() - GUT

    def body_screen(self) -> QPointF:
        return QPointF(self.web_w() / 2 + self.body_x, self.body_y)

    def body_page(self) -> QPointF:
        b = self.body_screen()
        return QPointF(b.x(), b.y() + self.scroll)

    def web_shooter_page(self) -> QPointF:
        """World position of the red sensor, including the current body lean."""
        body = self.body_page()
        scale = spider_body_scale(self.height())
        angle = math.radians(self.body_angle)
        local_y = BODY_SENSOR_Y * scale
        return QPointF(body.x() - local_y * math.sin(angle),
                       body.y() + local_y * math.cos(angle))

    def chip_rect(self, slot: int) -> QRectF:
        return QRectF(self.gutter_left() + 12, 48 + slot * (CHIP_H + 6), GUT - 24, CHIP_H)

    def _rotated_body_offset(self, x: float, y: float) -> QPointF:
        """Rotate a chassis-local point around the body centre."""
        angle = math.radians(self.body_angle)
        c, sn = math.cos(angle), math.sin(angle)
        return QPointF(x * c - y * sn, x * sn + y * c)

    def _hip_offset(self, i: int) -> QPointF:
        side = -1 if i < NLEGS // 2 else 1
        row = i % (NLEGS // 2)            # 0 = rear ... 3 = front
        # Start each leg just inside the body outline. The chassis is painted
        # after the legs, masking the inner end so every limb visibly emerges
        # directly from the black body rather than appearing detached.
        anchor_x = side * (BODY_WIDTH * 0.5 - 1.8)
        # Two close pairs of roots: rear + rear-middle, then front-middle + front.
        # The exact same row geometry is shared by both sides.
        anchor_y = HIP_ROW_Y[row]
        return QPointF(anchor_x, anchor_y)

    def _ideal(self, i: int) -> QPointF:
        """Vary the foothold with the scan and clamp it to the visible page."""
        bp = self.body_page()
        focus_x = self.focus_target.x if self.focus_target else None
        return walking_foothold(i, bp.x(), bp.y(), self.phase,
                                self.web_w(), self.scroll, self.view_h, focus_x,
                                self.body_angle)

    # ── walk control ─────────────────────────────────────
    def start(self, targets, page_h: float, view_h: float, preserve: bool = False):
        grabbed = list(self.grabbed) if preserve else []
        chips = list(self.chips) if preserve else []
        self.targets = targets
        self.target_ys = [target.y for target in targets]
        # Compute text importance once. Re-running regex scoring for every word
        # on every 30 ms timer tick made long pages unnecessarily expensive.
        context_bonuses: dict[str, float] = {}
        self.target_importance = []
        self.target_score_by_id = {}
        for target in targets:
            bonus = context_bonuses.get(target.context)
            if bonus is None:
                bonus = context_importance_bonus(target.context)
                context_bonuses[target.context] = bonus
            score = target_importance(target.text, target.head, context_bonus=bonus)
            self.target_importance.append(score)
            self.target_score_by_id[id(target)] = score
        self.page_h = page_h
        self.view_h = view_h
        self.scroll = 0.0
        # Start in the upper-middle and visibly advance toward the lower-middle.
        self.body_base = max(FOOT_MARGIN + BODY_HEIGHT * 0.55,
                            min(0.30 * view_h, view_h * 0.40))
        self.body_y = self.body_base
        self.hold = 0.0
        self.focus_hold = 0
        self.last_focus_key = None
        self.focus_memory = set()
        self.last_body_x = 0.0
        self.body_angle = 0.0
        self.last_lateral_step = 0.0
        self.at_end = False
        self.grace = 0
        self.finished_once = True
        self.chips = chips
        self.grabbed = grabbed
        self.web_shots = []
        self.active = True
        self.gait_group_index = 0
        self.gait_group_started = False
        self.swing_delay = [0.0] * NLEGS
        self.focus_target = None
        self.focus_x_smooth = None
        self.focus_y_smooth = None
        for i in range(NLEGS):
            ideal = self._ideal(i)
            self.world[i] = QPointF(ideal)
            self.mode[i] = "stance"
            self.leg_hold[i] = 0.0
        self.update()

    def stop(self):
        self.active = False
        self.at_end = False
        self.update()

    def sync_real_scroll(self, sy: float, sh: float, ih: float):
        """Called with the browser's own numbers, so the end is detected from the real page."""
        if not self.active:
            return
        self.page_h = sh
        if abs(sy - self.scroll) > 4:
            self.scroll = sy
        if sy + ih >= sh - 3:
            self.at_end = True

    def _grab(self, t: Target):
        t.done = True
        self.grabbed.append(t.text)
        color = QColor("#eef3f8") if t.head else fig_color(t.text)
        self.chips.append(Chip(QPointF(t.x, t.y - self.scroll), t.text, color))
        if self.on_grab:
            self.on_grab(t)

    def _swinging(self) -> int:
        return sum(1 for m in self.mode if m == "swing")

    def _may_lift(self, i: int, emergency: bool = False) -> bool:
        if self._swinging() >= self.max_swing:
            return False
        group = self.GAIT_GROUPS[self.gait_group_index]
        return i in group

    def _start_swing(self, i: int, to: QPointF, delay: float = 0.0):
        self.mode[i] = "swing"
        self.swing_from[i] = QPointF(self.world[i])
        self.swing_to[i] = QPointF(to)
        self.swing_p[i] = 0.0
        self.swing_delay[i] = max(0.0, delay)
        dist = math.hypot(to.x() - self.world[i].x(), to.y() - self.world[i].y())
        self.swing_len[i] = dist
        self.swing_lift[i] = min(52.0, 34.0 + 0.17 * dist)

    # ── tick ─────────────────────────────────────────────
    def _tick(self):
        if self.active and not self.paused:
            k = self.speed
            self.phase += 0.055 * k
            self.focus_target = self._select_focus_target()
            scan = body_sway(self.phase, self.web_w()) * 0.78
            self.focus_strength = 0.0
            if self.focus_target:
                importance = self.target_score_by_id.get(id(self.focus_target), 1.0)
                self.focus_strength = min(1.0, importance / 7.0)
                focus_key = self._focus_key(self.focus_target)
                # Give a genuinely useful, newly encountered point a short look.
                if importance >= self.FOCUS_HOLD_THRESHOLD and focus_key != self.last_focus_key:
                    self.focus_hold = max(self.focus_hold, self.FOCUS_HOLD_TICKS)
                    self.last_focus_key = focus_key
                max_sway = max(0.0, self.web_w() / 2 - 145.0 - FOOT_MARGIN)
                focused_x = max(-max_sway, min(max_sway,
                                               self.focus_target.x - self.web_w() / 2))
                if self.focus_x_smooth is None:
                    self.focus_x_smooth = self.body_x
                # Ease toward the target; never snap the body across the page.
                self.focus_x_smooth = approach(
                    self.focus_x_smooth, focused_x, self.FOCUS_CENTER_SPEED * k)
                desired_x = self.focus_x_smooth + scan * 0.10
            else:
                self.focus_x_smooth = None
                desired_x = scan
            self.last_body_x = self.body_x
            self.body_x = approach(self.body_x, desired_x, self.BODY_STEER_SPEED * k)
            # A small, damped body response gives weight to the alternating steps
            # without introducing a distracting bounce.
            swing_load = min(1.0, self._swinging() / 4.0)
            sniff = 1.0 if self.focus_hold > 0 else 0.0
            progress = self.scroll / max(1.0, self.page_h - self.view_h)
            forward_drift = min(0.30 * self.view_h, max(0.0, progress) * 0.30 * self.view_h)
            self.body_y = (self.body_base + forward_drift
                           + math.sin(self.phase * 1.65) * 1.65 * (1.0 - 0.5 * sniff)
                           + swing_load * 0.45 + sniff * 1.6)
            if not self.at_end:
                max_scroll = max(0.0, self.page_h - self.view_h)
                # Keep a steady reading pace. Important content slows the page only
                # slightly; a new high-value point gets one short glance.
                scan_rate = self.BASE_SCAN_SPEED * (
                    1.0 - (1.0 - self.FOCUS_SCAN_FACTOR) * self.focus_strength)
                # wandering, not mechanical: the pace drifts slightly, as if it is looking around
                scan_rate *= 1.0 + 0.12 * math.sin(self.phase * 0.37) + 0.05 * math.sin(self.phase * 0.91)
                if self.focus_hold > 0:
                    scan_rate *= self.SNIFF_SCAN_FACTOR
                    self.focus_hold = max(0, self.focus_hold - 1)

                # Lean the whole spider into its actual diagonal travel. The page
                # scroll is its forward movement; body_x supplies its lateral
                # movement. A little acceleration bank makes direction changes
                # feel like a turn rather than a simple side-to-side slide.
                lateral_step = self.body_x - self.last_body_x
                forward_step = max(0.55 * k, scan_rate * k)
                travel_angle = -math.degrees(math.atan2(lateral_step, forward_step))
                lateral_accel = lateral_step - self.last_lateral_step
                turn_bank = max(-5.0, min(5.0, -lateral_accel * 2.0))
                target_angle = max(-32.0, min(32.0, travel_angle * 0.78 + turn_bank))
                self.body_angle = approach(self.body_angle, target_angle, 2.8 * k)
                self.last_lateral_step = lateral_step

                nxt = min(self.scroll + scan_rate * k, max_scroll)
                if nxt > self.scroll:
                    self.scroll = nxt
                    if self.want_scroll:
                        self.want_scroll(nxt)
                if self.scroll >= max_scroll - 0.5:
                    self.at_end = True
            else:
                # Once forward scanning ends, let the body settle upright.
                self.body_angle = approach(self.body_angle, 0.0, 2.0 * k)
                self.last_lateral_step = 0.0
            self._update_legs(k, settle=self.at_end)
            if self.at_end:
                self.grace += 1
            if self.at_end and (self.grace >= self.GRACE_TICKS
                                or (not any(m == "swing" for m in self.mode)
                                    and not self.web_shots and all(c.landed for c in self.chips))):
                self.active = False
                self.at_end = False
                if self.walk_finished:
                    self.walk_finished()
        elif not self.active and not self.paused:
            # Also recover smoothly when the user manually stops a scan.
            self.body_angle = approach(self.body_angle, 0.0, 1.8 * self.speed)
        for c in self.chips:
            if not c.landed:
                c.t += 0.04 * self.speed
                if c.t >= 1.0:
                    c.landed = True
        landed = [c for c in self.chips if c.landed]
        if len(landed) > MAX_CHIPS:
            drop = set(map(id, landed[:len(landed) - MAX_CHIPS]))
            self.chips = [c for c in self.chips if id(c) not in drop]
        self.update()

    def _update_legs(self, k: float, settle: bool = False):
        shots = []
        for shot in self.web_shots:
            shot.progress = min(1.0, shot.progress + 0.095 * k)
            target = self.targets[shot.target]
            if shot.progress >= 1.0:
                if not target.done:
                    self._grab(target)
            else:
                shots.append(shot)
        self.web_shots = shots

        # 1) Finish stance steps and update the planted feet.
        for i in range(NLEGS):
            if self.mode[i] != "swing":
                continue
            if self.swing_delay[i] > 0.0:
                self.swing_delay[i] = max(0.0, self.swing_delay[i] - 0.030 * k)
                if self.swing_delay[i] > 0.0:
                    continue
            # A slightly longer air phase makes lift, fold and landing legible
            # instead of snapping each foot between two endpoints.
            rate = 0.096 * k * min(1.12, max(0.88, self.swing_len[i] / 90.0))
            self.swing_p[i] = min(1.0, self.swing_p[i] + rate)
            if self.swing_p[i] >= 1.0:
                self.mode[i] = "stance"
                self.world[i] = QPointF(self.swing_to[i])
                self.leg_hold[i] = 0.12
            else:
                e = smootherstep(self.swing_p[i])
                a, b = self.swing_from[i], self.swing_to[i]
                self.world[i] = QPointF(a.x() + (b.x() - a.x()) * e,
                                        a.y() + (b.y() - a.y()) * e)

        for i in range(NLEGS):
            if self.leg_hold[i] > 0:
                self.leg_hold[i] = max(0.0, self.leg_hold[i] - 0.030 * k)

        # Advance to the opposite diagonal tetrapod only after all four feet
        # from the current group have landed and are carrying weight again.
        if self.gait_group_started:
            group = self.GAIT_GROUPS[self.gait_group_index]
            if all(self.mode[j] == "stance" for j in group):
                self.gait_group_index = (self.gait_group_index + 1) % len(self.GAIT_GROUPS)
                self.gait_group_started = False

        if settle:
            return
        # 2) Shoot nearby words, preferring headings, figures and meaningful terms.
        pairs = []
        for i in range(NLEGS):
            if self.mode[i] != "stance" or self.leg_hold[i] > 0:
                continue
            foot_y = self.world[i].y()
            first = bisect_left(self.target_ys, foot_y - WEB_SHOT_DISTANCE)
            last = bisect_right(self.target_ys, foot_y + WEB_SHOT_DISTANCE)
            for j in range(first, last):
                t = self.targets[j]
                if t.done or t.claimed:
                    continue
                d = math.hypot(self.world[i].x() - t.x, self.world[i].y() - t.y)
                if d <= WEB_SHOT_DISTANCE:
                    pairs.append((d, -self.target_importance[j], i, j))
        pairs.sort()
        used_legs, used_words = set(), set()
        for _, _, i, j in pairs:
            if len(self.web_shots) >= 2:
                break
            if i in used_legs or j in used_words:
                continue
            used_legs.add(i)
            used_words.add(j)
            self.targets[j].claimed = True
            self.web_shots.append(WebShot(self.web_shooter_page(), j))

        # 3) Alternating diagonal crawl. Four feet move as a rear-to-front
        # travelling wave while the other four remain planted. Every lifted
        # foot follows a raised arc; the opposite group waits until all four
        # have landed and can carry weight again.
        group = self.GAIT_GROUPS[self.gait_group_index]
        if not self.gait_group_started and all(self.mode[j] == "stance" for j in group):
            needs_step = False
            for i in group:
                foot = self.world[i]
                screen_y = foot.y() - self.scroll
                edge_soon = (foot.x() < FOOT_MARGIN + 24
                             or foot.x() > self.web_w() - FOOT_MARGIN - 24
                             or screen_y < FOOT_MARGIN + 42
                             or screen_y > self.view_h - FOOT_MARGIN - 42)
                if self._drift(i) > self.STEP_DIST or edge_soon:
                    needs_step = True
                    break
            if needs_step and self._swinging() == 0:
                for order, i in enumerate(group):
                    self._start_swing(i, self._ideal(i),
                                      delay=order * self.GAIT_STAGGER)
                self.gait_group_started = True

    @staticmethod
    def _focus_key(target: Target) -> str:
        block = re.sub(r"\s+", " ", target.context.casefold()).strip()[:90]
        anchor_y = target.group_y if target.group_y is not None else target.y
        if block:
            return f"{block}:{round(anchor_y / 36)}"
        return f"{target.text.casefold()}:{round(target.x / 24)}:{round(target.y / 24)}"

    def _select_focus_target(self) -> Target | None:
        """Pick a nearby, worthwhile, not-yet-inspected target in O(local words).

        Targets are sorted by page Y, so bisect avoids rescanning every word in a
        long article on every animation frame. A small hysteresis bonus prevents
        the spider from twitching between equally attractive words.
        """
        if not self.targets:
            return None
        body = self.body_page()
        first = bisect_left(self.target_ys, body.y() - self.REACH)
        last = bisect_right(self.target_ys, body.y() + self.REACH)
        best, best_score = None, 0.0
        for index in range(first, last):
            target = self.targets[index]
            if target.done or target.claimed:
                continue
            if not 0 <= target.y - self.scroll <= self.view_h:
                continue
            distance = math.hypot(target.x - body.x(), target.y - body.y())
            if distance > self.REACH:
                continue
            importance = self.target_importance[index]
            vertical = target.y - body.y()
            ahead_bonus = 1.12 if vertical >= -35 else 0.82
            score = importance * ahead_bonus / (1.0 + distance / self.REACH)
            key = self._focus_key(target)
            if target is self.focus_target:
                score *= 1.22  # don't jitter away from the current focus
            elif key in self.focus_memory:
                score *= 0.28  # curiosity favours something not inspected yet
            else:
                score *= 1.06
            if score > best_score:
                best, best_score = target, score
        if best is not None:
            key = self._focus_key(best)
            if key != self.last_focus_key:
                self.focus_memory.add(key)
        return best

    def _drift(self, i: int) -> float:
        ideal = self._ideal(i)
        return math.hypot(self.world[i].x() - ideal.x(), self.world[i].y() - ideal.y())

    # ── painting ─────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        gl = self.gutter_left()
        p.fillRect(QRectF(gl, 0, GUT, self.height()), QColor(PANEL))
        p.setPen(QPen(QColor(EDGE), 1))
        p.drawLine(QPointF(gl, 0), QPointF(gl, self.height()))
        mono = QFont("DejaVu Sans Mono", 9)
        p.setFont(mono)
        p.setPen(QColor(MUTED))
        p.drawText(QPointF(gl + 12, 24), f"GRABBED TEXT · {len(self.grabbed)}")

        slot = 0
        for c in self.chips:
            if c.landed:
                r = self.chip_rect(slot)
                slot += 1
            else:
                t = min(1.0, c.t)
                dst = self.chip_rect(min(slot, MAX_CHIPS - 1))
                cx = c.src.x() + (dst.center().x() - c.src.x()) * t
                cy = c.src.y() + (dst.center().y() - c.src.y()) * t
                w = 110 + (dst.width() - 110) * t
                r = QRectF(cx - w / 2, cy - CHIP_H / 2, w, CHIP_H)
            self._chip(p, r, c.text, c.color)

        for shot in self.web_shots:
            self._paint_web_shot(p, shot)

        if self.active or self.at_end or self.finished_once:
            self._paint_spider(p)
        p.end()

    def _paint_web_shot(self, p: QPainter, shot: WebShot):
        target = self.targets[shot.target]
        start = QPointF(shot.start.x(), shot.start.y() - self.scroll)
        end = QPointF(target.x, target.y - self.scroll)
        progress = shot.progress
        tip = QPointF(start.x() + (end.x() - start.x()) * progress,
                      start.y() + (end.y() - start.y()) * progress)
        p.setPen(QPen(QColor(0, 20, 25, 180), 3.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(start, tip)
        p.setPen(QPen(WEB_SHOT_COLOR, 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(start, tip)
        p.setPen(Qt.NoPen)
        p.setBrush(WEB_SHOT_COLOR)
        p.drawEllipse(tip, 2.5, 2.5)

    def _paint_spider(self, p: QPainter):
        body = self.body_screen()
        bob = math.sin(self.phase * 1.65) * 1.55
        body = QPointF(body.x(), body.y() + bob)
        body_scale = spider_body_scale(self.height())
        half = NLEGS // 2

        # Feet remain in page coordinates, while their hip pivots rotate with
        # the chassis. This makes the body visibly lean without sliding planted feet.
        for i in range(NLEGS):
            side = -1 if i < half else 1
            o = self._hip_offset(i)
            rotated = self._rotated_body_offset(o.x() * body_scale,
                                                o.y() * body_scale)
            hip = QPointF(body.x() + rotated.x(), body.y() + rotated.y())
            swinging = self.mode[i] == "swing"
            if swinging:
                u = self.swing_p[i]
                lift = (math.sin(math.pi * u) ** 1.25) * self.swing_lift[i]
            else:
                lift = 0.0
            wpos = self.world[i]
            foot = QPointF(wpos.x(), wpos.y() - self.scroll - lift)
            joints = leg_joints(
                hip, foot, side, i % half, self.body_angle,
                self.swing_p[i] if swinging else None,
            )
            # Front-most and rear-most legs are heavier; all rows share the
            # same mirrored knee/ankle articulation and flex during swing.
            widths = ((3.8, 3.5, 3.0, 2.0) if (i % half) in (0, 3)
                      else (3.4, 3.1, 2.7, 1.8))
            limb_color = LEG_SWING_COLOR if swinging else LEG_COLOR
            for k_seg in range(4):
                a, b = joints[k_seg], joints[k_seg + 1]
                p.setPen(QPen(QColor(0, 0, 0, 235), widths[k_seg] + 1.5,
                              Qt.SolidLine, Qt.RoundCap))
                p.drawLine(a, b)
                p.setPen(QPen(limb_color, widths[k_seg], Qt.SolidLine, Qt.RoundCap))
                p.drawLine(a, b)
            p.setPen(QPen(LEG_JOINT_EDGE, 0.75))
            p.setBrush(LEG_JOINT_COLOR)
            for joint_index, jt in enumerate(joints[1:-1], start=1):
                # Outer-pair knees are slightly more visible; rear and front
                # receive the same treatment so neither end looks unarticulated.
                radius = 2.55 if (i % half in (0, 3) and joint_index == 2) else 2.0
                p.drawEllipse(jt, radius, radius)
            p.setPen(QPen(LEG_JOINT_EDGE, 0.65))
            p.setBrush(LEG_COLOR if not swinging else LEG_SWING_COLOR)
            p.drawEllipse(foot, 3.0, 3.0)

        # A subtle red halo remains close to the centre; the chassis itself is black.
        glow_radius = BODY_GLOW_RADIUS * body_scale
        glow = QRadialGradient(body, glow_radius)
        glow.setColorAt(0, BODY_GLOW)
        glow.setColorAt(1, QColor(255, 24, 48, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(body, glow_radius, glow_radius)

        # Rotate all body-local details around the centre. The legs are drawn
        # first, so this chassis pass masks their inner ends and keeps the hinges
        # visibly attached while the body leans.
        p.save()
        p.translate(body.x(), body.y())
        p.rotate(self.body_angle)
        p.translate(-body.x(), -body.y())

        half_w = BODY_WIDTH * 0.5 * body_scale
        half_h = BODY_HEIGHT * 0.5 * body_scale
        rect = QRectF(body.x() - half_w, body.y() - half_h,
                      half_w * 2.0, half_h * 2.0)
        p.setBrush(BODY_FILL)
        p.setPen(QPen(BODY_EDGE, 1.8 * body_scale))
        p.drawRoundedRect(rect, 2.8 * body_scale, 2.8 * body_scale)

        # Red circular sensor inside the black chassis.
        sensor = QPointF(body.x(), body.y() + BODY_SENSOR_Y * body_scale)
        sensor_glow_radius = 13.0 * body_scale
        sensor_glow = QRadialGradient(sensor, sensor_glow_radius)
        sensor_glow.setColorAt(0.0, SENSOR_GLOW)
        sensor_glow.setColorAt(1.0, QColor(255, 18, 42, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(sensor_glow))
        p.drawEllipse(sensor, sensor_glow_radius, sensor_glow_radius)
        p.setPen(QPen(QColor(93, 8, 20), 1.0 * body_scale))
        p.setBrush(SENSOR_RED)
        p.drawEllipse(sensor, BODY_SENSOR_RADIUS * body_scale,
                      BODY_SENSOR_RADIUS * body_scale)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 132, 145))
        p.drawEllipse(QPointF(sensor.x() - 0.8 * body_scale,
                              sensor.y() - 0.8 * body_scale),
                      0.8 * body_scale, 0.8 * body_scale)

        # Dark graphite hinge caps sit on the chassis edge and match the
        # rotated hip positions exactly.
        p.setPen(QPen(BODY_EDGE, 0.9 * body_scale))
        p.setBrush(BODY_HINGE_CORE)
        for i in range(NLEGS):
            offset = self._hip_offset(i)
            side = -1 if i < NLEGS // 2 else 1
            hinge = QPointF(body.x() + side * (BODY_WIDTH * 0.5 - 0.8) * body_scale,
                            body.y() + offset.y() * body_scale)
            p.drawEllipse(hinge, 2.35 * body_scale, 2.35 * body_scale)
            p.setPen(Qt.NoPen)
            p.setBrush(BODY_HINGE)
            p.drawEllipse(hinge, 0.85 * body_scale, 0.85 * body_scale)
            p.setPen(QPen(BODY_EDGE, 0.9 * body_scale))
            p.setBrush(BODY_HINGE_CORE)
        p.restore()

    def _chip(self, p: QPainter, r: QRectF, text: str, color: QColor):
        p.setPen(QPen(color, 1.2))
        fill = QColor(color)
        fill.setAlpha(45)
        p.setBrush(fill)
        p.drawRoundedRect(r, 5, 5)
        p.setPen(color)
        p.setFont(QFont("DejaVu Sans Mono", 9))
        p.drawText(r.adjusted(8, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, text[:34])


class Stage(QWidget):
    """The web view on the left; the spider overlay covers the whole stage."""

    def __init__(self):
        super().__init__()
        self.web = QWebEngineView(self)
        self.overlay = SpiderOverlay(self)
        self.overlay.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.web.setGeometry(0, 0, self.width() - GUT, self.height())
        self.overlay.setGeometry(0, 0, self.width(), self.height())


# ─────────────────────────────────────────────────────────────
# Side panel
# ─────────────────────────────────────────────────────────────

def _heading(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet("color:#eef3f8; font-weight:700; padding-top:10px; letter-spacing:1px;")
    return lab


class SidePanel(QFrame):
    def __init__(self):
        super().__init__()
        self.setFixedWidth(340)
        self.setStyleSheet(f"QFrame {{ background:{PANEL}; border-left:1px solid {EDGE}; }}"
                           f"QLabel {{ color:{TXT}; border:none; background:transparent; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(4)
        self.title = QLabel("—")
        self.title.setWordWrap(True)
        self.title.setStyleSheet("color:#ffffff; font-size:15px; font-weight:700;")
        lay.addWidget(self.title)
        lay.addWidget(_heading("CALCULATED"))
        self.calc = QLabel("—")
        self.calc.setTextFormat(Qt.RichText)
        lay.addWidget(self.calc)
        lay.addWidget(_heading("SUMMARY"))
        self.summary = QTextBrowser()
        self.summary.setStyleSheet(f"QTextBrowser {{ background:{PANEL}; color:{TXT}; border:1px solid {EDGE};"
                                   " font-size:12px; }")
        lay.addWidget(self.summary, 1)
        self.send_btn = QPushButton("Send summary")
        self.send_btn.setStyleSheet(BTN_CSS)
        self.send_btn.setEnabled(False)
        lay.addWidget(self.send_btn)
        self.saved = QLabel("")
        self.saved.setWordWrap(True)
        self.saved.setStyleSheet(f"color:{MUTED}; font-size:11px;")
        lay.addWidget(self.saved)

    def set_page(self, title: str, text: str, headings: int, targets: int):
        self.title.setText(title or "—")
        self.stats = {
            "words": len(text.split()),
            "headings": headings,
            "targets": targets,
            "grabbed": 0,
            "summary_points": 0,
        }
        self._render_stats()
        self.summary.setPlainText("")
        self.send_btn.setEnabled(False)
        self.saved.setText("")

    def update_grabbed(self, count: int):
        self.stats["grabbed"] = max(0, int(count))
        self._render_stats()

    def update_summary_points(self, count: int):
        self.stats["summary_points"] = max(0, int(count))
        self._render_stats()

    def _render_stats(self):
        rows = [
            ("Words", f"{self.stats.get('words', 0):,}"),
            ("Headings", f"{self.stats.get('headings', 0):,}"),
            ("Extracted targets", f"{self.stats.get('targets', 0):,}"),
            ("Grabbed by spider", f"{self.stats.get('grabbed', 0):,}"),
            ("Summary points", f"{self.stats.get('summary_points', 0):,}"),
        ]
        self.calc.setText("<table cellspacing=2>" + "".join(
            f"<tr><td style='color:{MUTED}'>{escape(a)}</td>"
            f"<td align=right style='padding-left:24px;color:#eef3f8'>{escape(b)}</td></tr>"
            for a, b in rows) + "</table>")


# ─────────────────────────────────────────────────────────────
# Main window
# ─────────────────────────────────────────────────────────────

STOPWORDS = set("""a an the and or but if of to in on at by for with from as is are was were be been being
this that these those it its it's we our you your they their he she his her i me my not no yes do does did
have has had will would can could should may might must than then so such also into over about after before
more most other some any each all both either neither per via up down out off just only very what which who
whom whose when where why how there here while because until again further once same own s t""".split())

SENT_RE = re.compile(r"(?<=[.!?])\s+")


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[^\W\d_][\w-]{2,}", text.lower(), flags=re.UNICODE)
            if w not in STOPWORDS]


def summarize(text: str, grabbed: list[str], title: str = "", n: int = 7) -> dict:
    """Extractive summary with TF-IDF scoring, position bonus, and de-duplication (no model needed).

    Returns {"points": [...sentences in document order...], "figures": [(label, value, sentence)]}.
    """
    raw = [seg.strip() for block in re.split(r"\n+", text or "") for seg in SENT_RE.split(block)]
    sents = [x for x in raw if 40 <= len(x) <= 320 and " | " not in x and "\t" not in x]
    if not sents:
        return {"points": [], "figures": []}

    doc_tokens = [set(_tokens(x)) for x in sents]
    df: dict[str, int] = {}
    for toks in doc_tokens:
        for w in toks:
            df[w] = df.get(w, 0) + 1
    N = len(sents)
    grabbed_low = [g.lower() for g in grabbed if g]

    scores = []
    for idx, (sent, toks) in enumerate(zip(sents, doc_tokens)):
        if not toks:
            scores.append(0.0)
            continue
        tfidf = sum(math.log((N + 1) / (df[w] + 0.5)) for w in toks) / math.sqrt(len(toks))
        score = tfidf
        if any(g in sent.lower() for g in grabbed_low if len(g) > 6):
            score += 1.5                               # the spider read something in this sentence
        nums = len(re.findall(r"\d", sent))
        score += min(1.0, nums / 25.0)                 # sentences with figures carry facts
        if idx < max(3, N // 5):
            score += 0.4                               # the start of a document usually frames it
        scores.append(score)

    order = sorted(range(N), key=lambda i: -scores[i])
    chosen: list[int] = []
    for i in order:
        if len(chosen) >= n:
            break
        if scores[i] <= 0:
            continue
        redundant = any(len(doc_tokens[i] & doc_tokens[j]) / max(1, len(doc_tokens[i] | doc_tokens[j])) > 0.45
                        for j in chosen)
        if not redundant:
            chosen.append(i)
    points = [sents[i] for i in sorted(chosen)]

    figures, seen = [], set()
    for sent in sents:
        for m in re.finditer(r"([A-Za-z][A-Za-z ,'\-]{3,50}?)\s*(?:of|was|were|reached|is|at|up|down|rose|fell|to)?\s*"
                             r"([\$€£]?\(?-?\d[\d,\.]*\)?\s?(?:%|million|billion)?)", sent):
            label, value = m.group(1).strip(" ,"), m.group(2).strip()
            if not value or value in seen or len(label) < 4:
                continue
            if not re.search(r"[,.%$€£]|million|billion|\d{3}", value):
                continue                                   # skip "1" from "Section 1:"
            seen.add(value)
            figures.append((label[-44:], value, sent))
            if len(figures) >= 8:
                break
        if len(figures) >= 8:
            break
    return {"points": points, "figures": figures}


def is_tradingview_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == "tradingview.com" or host.endswith(".tradingview.com")


def tradingview_symbol(url: str) -> str | None:
    parsed = urlparse(url)
    if not is_tradingview_url(url):
        return None
    symbol = parse_qs(parsed.query).get("symbol", [None])[0]
    if symbol:
        return symbol.upper()
    parts = parsed.path.strip("/").split("/")
    if "symbols" in parts:
        index = parts.index("symbols")
        if index + 1 < len(parts):
            return parts[index + 1].replace("-", ":", 1).upper()
    return None


def yahoo_symbol(tv_symbol: str) -> str | None:
    exchange, separator, symbol = tv_symbol.upper().partition(":")
    if not separator:
        symbol = exchange
        exchange = ""
    symbol = symbol.removesuffix(".P")
    indices = {"SPX": "^GSPC", "SP:SPX": "^GSPC", "NDX": "^NDX", "DJI": "^DJI",
               "RUT": "^RUT", "VIX": "^VIX"}
    if tv_symbol.upper() in indices:
        return indices[tv_symbol.upper()]
    if exchange in {"FX", "OANDA", "FOREXCOM"} and len(symbol) == 6:
        return f"{symbol}=X"
    if exchange in {"BINANCE", "COINBASE", "KRAKEN", "BITSTAMP"}:
        if symbol.endswith(("USDT", "BUSD")):
            return f"{symbol[:-4]}-USD"
        if symbol.endswith("USD") and len(symbol) > 3:
            return f"{symbol[:-3]}-USD"
    if symbol.endswith("1!"):
        symbol = f"{symbol[:-2]}=F"
    if not re.fullmatch(r"[A-Z0-9.^=-]{1,24}", symbol):
        return None
    return symbol


def yahoo_chart_settings(url: str) -> tuple[str, str]:
    selected = parse_qs(urlparse(url).query).get("interval", ["1D"])[0].upper()
    intervals = {
        "1": ("1m", "1d"), "3": ("1m", "1d"), "5": ("5m", "5d"),
        "15": ("15m", "5d"), "30": ("30m", "1mo"), "45": ("60m", "1mo"),
        "60": ("60m", "1mo"), "120": ("60m", "1mo"), "240": ("60m", "1mo"),
        "D": ("1d", "3mo"), "1D": ("1d", "3mo"),
        "W": ("1wk", "1y"), "1W": ("1wk", "1y"),
        "M": ("1mo", "5y"), "1M": ("1mo", "5y"),
    }
    return intervals.get(selected, ("1d", "3mo"))


def analyze_yahoo_chart(payload: dict, ticker: str, interval: str) -> str:
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise ValueError(str(chart["error"].get("description") or "Yahoo Finance returned an error"))
    results = chart.get("result") or []
    if not results:
        raise ValueError("No market data was returned for this symbol")
    result = results[0]
    quote_data = (result.get("indicators", {}).get("quote") or [{}])[0]
    closes = [float(value) for value in (quote_data.get("close") or []) if value is not None]
    highs = [float(value) for value in (quote_data.get("high") or []) if value is not None]
    lows = [float(value) for value in (quote_data.get("low") or []) if value is not None]
    volumes = [float(value) for value in (quote_data.get("volume") or []) if value is not None]
    if len(closes) < 2:
        raise ValueError("Not enough price history to calculate indicators")

    latest, previous = closes[-1], closes[-2]
    change_pct = (latest - previous) / previous * 100 if previous else 0.0
    timestamps = result.get("timestamp") or []
    latest_time = (datetime.fromtimestamp(timestamps[-1]).astimezone().strftime("%Y-%m-%d %H:%M")
                   if timestamps else "Unknown")
    sma20 = sum(closes[-20:]) / 20 if len(closes) >= 20 else None
    sma50 = sum(closes[-50:]) / 50 if len(closes) >= 50 else None
    support = min(lows[-20:]) if lows else min(closes[-20:])
    resistance = max(highs[-20:]) if highs else max(closes[-20:])

    changes = [closes[i] - closes[i - 1] for i in range(max(1, len(closes) - 14), len(closes))]
    gains = [max(value, 0.0) for value in changes]
    losses = [max(-value, 0.0) for value in changes]
    average_gain = sum(gains) / len(gains) if gains else 0.0
    average_loss = sum(losses) / len(losses) if losses else 0.0
    rsi = 100.0 if average_loss == 0 and average_gain else (
        50.0 if average_loss == 0 else 100.0 - 100.0 / (1 + average_gain / average_loss))

    if sma50 is not None and sma20 is not None:
        trend = "Short-term uptrend" if latest > sma20 > sma50 else (
            "Short-term downtrend" if latest < sma20 < sma50 else "Mixed/neutral trend")
    elif sma20 is not None:
        trend = "Price is above the 20-period average" if latest > sma20 else (
            "Price is below the 20-period average")
    else:
        trend = "More data is required to identify the trend"

    currency = result.get("meta", {}).get("currency", "")
    fmt = lambda value: f"{value:,.4f}".rstrip("0").rstrip(".")
    lines = [
        f"Educational technical analysis: {ticker} · Yahoo Finance interval: {interval}",
        f"Latest data time: {latest_time} (local time)",
        f"Latest price: {fmt(latest)} {currency} · Last interval change: {change_pct:+.2f}%",
        trend,
        f"20-period support/low: {fmt(support)} · resistance/high: {fmt(resistance)}",
        f"RSI(14): {rsi:.1f}" if len(closes) >= 15 else "RSI(14): insufficient data",
    ]
    if sma20 is not None:
        lines.append(f"SMA(20): {fmt(sma20)}")
    if sma50 is not None:
        lines.append(f"SMA(50): {fmt(sma50)}")
    if len(volumes) >= 2:
        avg_volume = sum(volumes[-20:]) / min(20, len(volumes))
        lines.append(f"Latest interval volume: {volumes[-1]:,.0f} · Average volume: {avg_volume:,.0f}")
    lines.append("Data source: Yahoo Finance. This automated analysis is not a buy or sell recommendation.")
    return "\n".join(lines)


_LOCAL: dict = {}


def _clean_model_output(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    return text.strip()


def local_generate(prompt: str, max_tokens: int = 800) -> str:
    """Run a model on this computer. NEXUS_LOCAL_MODEL = path to a .gguf file, or to a folder
    with Hugging Face weights (for example Qwen3-1.7B). Returns "" if it cannot run."""
    path = os.environ.get("NEXUS_LOCAL_MODEL", "").strip()
    if not path:
        return ""
    if path.lower().endswith(".gguf"):
        if "llm" not in _LOCAL:
            from llama_cpp import Llama          # pip install llama-cpp-python
            _LOCAL["llm"] = Llama(model_path=path, n_ctx=8192,
                                  n_threads=max(2, (os.cpu_count() or 4) // 2), verbose=False)
        out = _LOCAL["llm"].create_chat_completion(
            messages=[{"role": "user", "content": prompt + " /no_think"}],
            max_tokens=max(180, min(800, int(max_tokens))), temperature=0.3)
        return _clean_model_output(out["choices"][0]["message"]["content"])
    if "model" not in _LOCAL:
        from transformers import AutoTokenizer, AutoModelForCausalLM   # pip install transformers torch
        _LOCAL["tok"] = AutoTokenizer.from_pretrained(path)
        _LOCAL["model"] = AutoModelForCausalLM.from_pretrained(path, torch_dtype="auto")
    tok, model = _LOCAL["tok"], _LOCAL["model"]
    msgs = [{"role": "user", "content": prompt}]
    try:
        text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    ids = tok(text, return_tensors="pt")
    out = model.generate(**ids, max_new_tokens=max(180, min(800, int(max_tokens))), do_sample=False)
    return _clean_model_output(tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True))


SUMMARY_CHUNK_SIZE = 12000


def split_text_chunks(text: str, chunk_size: int = SUMMARY_CHUNK_SIZE) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
            if boundary > start + chunk_size // 2:
                end = boundary + 1
        chunks.append(text[start:end])
        start = end
    return chunks


class SummaryWorker(QThread):
    done = Signal(str)
    error = Signal(str)

    def __init__(self, title: str, url: str, page_text: str, grabbed: list[str], extractive: str):
        super().__init__()
        self.title, self.url, self.page_text = title, url, page_text
        self.grabbed, self.extractive = grabbed, extractive

    def _prompt(self, text: str) -> str:
        return (
            "You are NEXUS SPIDER. Summarize the supplied document evidence accurately in English. "
            "Give a brief overview, the most important points, and notable figures. "
            "Preserve names and dates; do not invent missing information or give buy/sell advice. "
            "Be concise and avoid repeating the same point.\n\n"
            f"Page title: {self.title}\nURL: {self.url}\n\n"
            f"Text:\n{text}"
        )

    def _merge_prompt(self, notes: list[str], final: bool) -> str:
        task = ("Write the final English summary of the entire document: overview, key points, "
                "and important figures. Preserve conflicting or uncertain claims as such."
                if final else "Merge these section notes without dropping distinct facts.")
        return (
            "You are NEXUS SPIDER. " + task +
            " Use only the evidence below; do not give buy/sell recommendations.\n\n"
            f"Page title: {self.title}\nURL: {self.url}\n\n"
            f"Whole-text extractive overview:\n{self.extractive}\n\n"
            f"Section notes:\n" + "\n\n".join(notes)
        )

    def _generate(self, prompt: str, max_tokens: int) -> str:
        if os.environ.get("NEXUS_LOCAL_MODEL"):
            result = local_generate(prompt, max_tokens=max_tokens)
            if not result:
                raise ValueError("The local model returned an empty summary")
            return result
        raise RuntimeError("Set NEXUS_LOCAL_MODEL to a local GGUF file or local model directory")

    def run(self):
        try:
            # The extractive overview is computed immediately on the UI side and
            # already covers the whole document. Refine it with balanced excerpts
            # in one model call instead of making a long sequence of chunk calls.
            text = (self.page_text or "").strip()
            if not text:
                self.done.emit(self.extractive)
                return
            if len(text) <= 9000:
                source = text
            else:
                # Keep the prompt compact enough for an 8k context on a modest laptop.
                edge = 2800
                source = (
                    "Whole-document extractive overview:\n" + self.extractive[:3600]
                    + "\n\nBeginning of document:\n" + text[:edge]
                    + "\n\nEnd of document:\n" + text[-edge:]
                )
            result = self._generate(self._prompt(source), 520)
            self.done.emit(result or self.extractive)
        except (requests.RequestException, ValueError, RuntimeError, ImportError, OSError,
                TypeError, KeyError, IndexError, AttributeError) as exc:
            self.done.emit("")
            self.error.emit(str(exc)[:300])


class YahooChartWorker(QThread):
    done = Signal(str)
    error = Signal(str)

    def __init__(self, ticker: str, interval: str, period: str):
        super().__init__()
        self.ticker = ticker
        self.interval = interval
        self.period = period

    def run(self):
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(self.ticker, safe='')}"
        try:
            response = requests.get(
                url, params={"range": self.period, "interval": self.interval},
                headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            response.raise_for_status()
            analysis = analyze_yahoo_chart(response.json(), self.ticker, self.interval)
        except requests.RequestException as exc:
            self.error.emit(f"Yahoo Finance connection failed: {str(exc)[:240]}")
            return
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            self.error.emit(f"Chart data analysis failed: {str(exc)[:240]}")
            return
        self.done.emit(analysis)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NEXUS SPIDER")
        self.resize(1400, 900)
        self.page_text = ""
        self.page_url = ""
        self.page_title = ""
        self.summary_text = ""
        self.market_analysis = ""
        self.market_workers = []
        self.summary_workers = []
        self._summary_generation = 0
        self._llm_summary_url = ""
        self.session_pages = {}
        self._explicit_read = False
        self._preserve_next_page = False
        self._document_loading = False
        self._extracting_url = ""
        self._route_url = ""

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(12, 8, 12, 8)
        brand = QLabel("NEXUS SPIDER")
        brand.setStyleSheet("color:#ffffff; font-weight:700; letter-spacing:1px;")
        top.addWidget(brand)
        self.url = QLineEdit()
        self.url.setPlaceholderText("Enter a website URL and press Enter (e.g. https://example.com)")
        self.url.setStyleSheet(INPUT_CSS)
        self.url.returnPressed.connect(self.read_url)
        top.addWidget(self.url, 1)
        for label, fn in (("Read", self.read_url), ("Replay", self.replay)):
            b = QPushButton(label)
            b.setStyleSheet(BTN_CSS)
            b.clicked.connect(fn)
            top.addWidget(b)
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setCheckable(True)
        self.pause_btn.setStyleSheet(BTN_CSS)
        self.pause_btn.toggled.connect(self._toggle_pause)
        top.addWidget(self.pause_btn)
        stop_btn = QPushButton("Stop")
        stop_btn.setStyleSheet(BTN_CSS)
        stop_btn.clicked.connect(self.stop_reading)
        top.addWidget(stop_btn)
        for label, val in (("0.5×", 0.5), ("1×", 1.0), ("1.5×", 1.5), ("2×", 2.0)):
            b = QPushButton(label)
            b.setStyleSheet(BTN_CSS)
            b.clicked.connect(lambda _, v=val: self._set_speed(v))
            top.addWidget(b)
        root.addLayout(top)

        mid = QHBoxLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)
        self.stage = Stage()
        self.stage.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        mid.addWidget(self.stage, 1)
        self.side = SidePanel()
        mid.addWidget(self.side)
        mid_w = QWidget()
        mid_w.setLayout(mid)
        root.addWidget(mid_w, 1)

        self.status = QLabel("Ready — enter a website URL")
        self.status.setStyleSheet(f"color:{MUTED}; padding:6px 12px;")
        root.addWidget(self.status)
        self.setStyleSheet(f"QMainWindow {{ background:{BG}; }}")

        ov = self.stage.overlay
        ov.walk_finished = self._on_walk_finished
        ov.want_scroll = self._scroll_to
        ov.on_grab = self._on_grab
        self.stage.web.loadStarted.connect(self._on_load_started)
        self.stage.web.loadFinished.connect(self._on_loaded)
        self.stage.web.urlChanged.connect(self._on_url_changed)
        self._route_timer = QTimer(self)
        self._route_timer.setSingleShot(True)
        self._route_timer.timeout.connect(self._on_route_settled)
        self.side.send_btn.clicked.connect(self.send_summary)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self._poll_scroll)
        self.poll.start(250)

    # ── reading ──────────────────────────────────────────
    @staticmethod
    def _norm(u: str) -> str:
        return u if urlparse(u).scheme else "https://" + u

    @staticmethod
    def _same_site(first: str, second: str) -> bool:
        host_a = (urlparse(first).hostname or "").lower().removeprefix("www.")
        host_b = (urlparse(second).hostname or "").lower().removeprefix("www.")
        return bool(host_a and host_a == host_b)

    def read_url(self):
        raw = self.url.text().strip()
        if not raw:
            return
        url = self._norm(raw)
        if not rs._is_public_url(url):
            self.status.setText("This is not a public address. For trusted intranet sites, set NEXUS_ALLOW_PRIVATE=1.")
            return
        if not rs.Fetcher().allowed_by_robots(url):
            self.status.setText("robots.txt does not allow this page to be read.")
            return
        self.stage.overlay.stop()
        self._explicit_read = True
        self._preserve_next_page = False
        self.session_pages.clear()
        self.page_text = ""
        self.page_title = ""
        self.summary_text = ""
        self.market_analysis = ""
        self.page_url = url
        self.side.set_page(url, "", 0, 0)
        self.status.setText(f"Opening {url} …")
        self.stage.web.setUrl(QUrl(url))

    def replay(self):
        if self.page_url:
            self.url.setText(self.page_url)
            self.read_url()

    def _on_load_started(self):
        self._document_loading = True
        self._route_timer.stop()
        self.stage.overlay.stop()

    def _on_url_changed(self, url: QUrl):
        current = url.toString()
        if url.scheme() not in ("http", "https"):
            return
        self.url.setText(current)
        self._route_url = current
        if not self._explicit_read and not self._document_loading:
            self._route_timer.start(500)

    def _on_route_settled(self):
        current = self.stage.web.url().toString()
        if (current == self._route_url and current != self.page_url
                and self.stage.web.url().scheme() in ("http", "https")):
            self._begin_page_extract(current)

    def _on_loaded(self, ok: bool):
        self._document_loading = False
        current = self.stage.web.url().toString()
        if self.stage.web.url().scheme() not in ("http", "https"):
            return
        if not ok:
            self._explicit_read = False
            self.status.setText("Failed to load the page.")
            return
        self._begin_page_extract(current)

    def _begin_page_extract(self, current: str):
        self.stage.overlay.stop()
        self.market_analysis = ""
        explicit = self._explicit_read
        self._explicit_read = False
        preserve = not explicit and self._same_site(self.page_url, current)
        if not explicit and not rs.Fetcher().allowed_by_robots(current):
            self.page_url = current
            self._preserve_next_page = False
            self.stage.overlay.stop()
            self.status.setText("robots.txt does not allow this page to be read.")
            return
        if not preserve:
            self.session_pages.clear()
            self.page_text = ""
            self.page_title = ""
            self.summary_text = ""
        self._preserve_next_page = preserve
        self.page_url = current
        self.url.setText(current)
        self._tries = 0
        self._start_market_analysis(current)
        self._extract()

    def _extract(self):
        self._extracting_url = self.stage.web.url().toString()
        self.stage.web.page().runJavaScript(
            EXTRACT_JS, lambda raw, page_url=self._extracting_url: self._on_extracted(raw, page_url))

    def _on_extracted(self, raw, extracted_url: str):
        if extracted_url != self.stage.web.url().toString():
            return
        import json
        try:
            data = json.loads(raw) if isinstance(raw, str) and raw else None
        except ValueError:
            data = None
        if not data or not data.get("targets"):
            # the page may still be settling (scripts, fonts); try again a few times
            self._tries = getattr(self, "_tries", 0) + 1
            if self._tries <= 6:
                QTimer.singleShot(700, self._extract)
            else:
                self.status.setText("The page could not be read or contains no readable text.")
                if self.market_analysis:
                    self._show_market_summary()
            return
        current_page_text = data.get("text", "")
        self.page_title = data.get("title", "")
        self.session_pages[extracted_url] = (self.page_title, current_page_text)
        self.page_text = "\n\n".join(
            f"{title}\n{url}\n{text}" for url, (title, text) in self.session_pages.items())
        targets = [Target(float(t["x"]), float(t["y"]), t["text"], bool(t["head"]),
                          str(t.get("context", "")),
                          float(t["groupY"]) if t.get("groupY") is not None else None)
                   for t in data["targets"]]
        heads = sum(1 for t in targets if t.head)
        target_count = len(targets)
        self.side.set_page(self.page_title, current_page_text, heads, target_count)
        # Show a useful extractive summary right away. Reading animation and AI
        # refinement continue in parallel, so the user never waits for the spider
        # to reach the bottom before seeing the first result.
        self._summary_generation += 1
        self._llm_summary_url = ""
        self.summary_text = self._build_summary([])
        self.side.summary.setPlainText(self.summary_text)
        self.side.send_btn.setEnabled(bool(self.summary_text))
        if self.market_analysis:
            self._show_market_summary()
        self._start_summary_worker([])
        self.stage.web.page().runJavaScript("window.scrollTo(0, 0);")
        view_h = float(self.stage.web.height())
        ov = self.stage.overlay
        ov.paused = self.pause_btn.isChecked()
        ov.start(targets, float(data.get("pageHeight", view_h)), view_h,
                 preserve=self._preserve_next_page)
        self._preserve_next_page = False
        self.status.setText(f"Reading: {self.page_title or self.page_url} · {len(targets)} targets")

    def _start_market_analysis(self, page_url: str):
        symbol = tradingview_symbol(page_url)
        if not symbol:
            if is_tradingview_url(page_url):
                self.market_analysis = "No chart symbol was found in the page URL. Open a chart with a recognized symbol to analyze it."
            return
        ticker = yahoo_symbol(symbol)
        if not ticker:
            self.market_analysis = f"Unsupported TradingView symbol: {symbol}"
            return
        interval, period = yahoo_chart_settings(page_url)
        self.side.summary.setPlainText(f"Fetching {ticker} from Yahoo Finance…")
        worker = YahooChartWorker(ticker, interval, period)
        worker.done.connect(lambda text, url=page_url: self._on_market_analysis(text, url))
        worker.error.connect(lambda error, url=page_url: self._on_market_error(error, url))
        worker.finished.connect(self._cleanup_market_workers)
        self.market_workers.append(worker)
        worker.start()

    def _cleanup_market_workers(self):
        self.market_workers = [worker for worker in self.market_workers if worker.isRunning()]

    def _with_market_analysis(self, text: str) -> str:
        if not self.market_analysis or "## Technical Analysis" in text:
            return text
        return f"{text.rstrip()}\n\n## Technical Analysis\n{self.market_analysis}"

    def _on_market_analysis(self, analysis: str, page_url: str):
        if page_url != self.page_url:
            return
        self.market_analysis = analysis
        self._show_market_summary()

    def _on_market_error(self, error: str, page_url: str):
        if page_url != self.page_url:
            return
        self.market_analysis = f"Chart data is unavailable: {error}"
        self.status.setText(self.market_analysis)
        self._show_market_summary()

    def _show_market_summary(self):
        if self._llm_summary_url == self.page_url and self.summary_text:
            self.summary_text = self._with_market_analysis(self.summary_text)
        else:
            self.summary_text = self._with_market_analysis(
                self._build_summary(self.stage.overlay.grabbed))
        self.side.summary.setPlainText(self.summary_text)
        self.side.send_btn.setEnabled(bool(self.summary_text))

    def _poll_scroll(self):
        ov = self.stage.overlay
        if not ov.active or self.stage.web.url().scheme() not in ("http", "https"):
            return
        self.stage.web.page().runJavaScript(
            "JSON.stringify({sy: window.scrollY, sh: document.documentElement.scrollHeight, ih: window.innerHeight})",
            self._on_poll)

    def _on_poll(self, raw):
        import json
        try:
            d = json.loads(raw)
        except (TypeError, ValueError):
            return
        self.stage.overlay.sync_real_scroll(float(d["sy"]), float(d["sh"]), float(d["ih"]))

    def _scroll_to(self, y: float):
        self.stage.web.page().runJavaScript(f"window.scrollTo(0, {int(y)});")

    def _on_grab(self, t: Target):
        self.side.update_grabbed(len(self.stage.overlay.grabbed))
        self.status.setText(f"Collected: {t.text[:70]}")

    # ── after the walk ───────────────────────────────────
    def _start_summary_worker(self, grabbed: list[str] | None = None):
        if not os.environ.get("NEXUS_LOCAL_MODEL"):
            return
        worker = SummaryWorker(self.page_title, self.page_url, self.page_text,
                               list(grabbed or []), self.summary_text)
        if self.market_analysis:
            worker.page_text += f"\n\n{self.market_analysis}"
        page_url = self.page_url
        generation = self._summary_generation
        worker.done.connect(
            lambda text, url=page_url, gen=generation: self._on_llm_summary(text, url, gen))
        worker.error.connect(
            lambda error, url=page_url, gen=generation: self._on_llm_error(error, url, gen))
        worker.finished.connect(self._cleanup_summary_workers)
        self.summary_workers.append(worker)
        worker.start()

    def _on_walk_finished(self):
        ov = self.stage.overlay
        # Keep an already-finished AI summary. Otherwise refresh the instant
        # extractive summary with the words the spider actually inspected.
        if self._llm_summary_url != self.page_url:
            self.summary_text = self._build_summary(ov.grabbed)
            self.side.summary.setPlainText(self.summary_text)
            self.side.send_btn.setEnabled(bool(self.summary_text))
        if any(worker.isRunning() for worker in self.summary_workers):
            self.status.setText(
                f"Movement finished · {len(ov.grabbed)} items inspected; local summary refinement is still running.")
        else:
            self.status.setText(
                f"Scan finished · {len(ov.grabbed)} items inspected; the initial summary is ready.")

    def _cleanup_summary_workers(self):
        self.summary_workers = [worker for worker in self.summary_workers if worker.isRunning()]

    def _on_llm_error(self, error: str, page_url: str, generation: int):
        if page_url == self.page_url and generation == self._summary_generation:
            self.status.setText(f"Initial summary is ready; local refinement failed: {error}")

    def _on_llm_summary(self, text: str, page_url: str, generation: int):
        if page_url != self.page_url or generation != self._summary_generation:
            return
        if text:
            self.summary_text = self._with_market_analysis(text)
            self._llm_summary_url = page_url
            self.side.summary.setPlainText(self.summary_text)
            self.side.send_btn.setEnabled(True)
            if self.stage.overlay.active:
                self.status.setText("Local summary is ready; the spider is still scanning the page.")
            else:
                self.status.setText("Local summary is ready. Select Send summary to save it.")
        else:
            self.status.setText("The initial summary is ready; the local model returned no additional text.")

    def _build_summary(self, grabbed: list[str]) -> str:
        if not grabbed and not self.page_text and not self.market_analysis:
            return "No text was collected."
        res = summarize(self.page_text, grabbed, self.page_title)
        self.side.update_summary_points(len(res.get("points", [])))
        lines = [f"# {self.page_title or self.page_url}", "## Pages"]
        lines.extend(f"- {url}" for url in self.session_pages)
        lines.append("")
        lines.append("## Key Points")
        lines += [f"- {p[:300]}" for p in res["points"]] or ["- (Not enough text was found to create a summary.)"]
        if res["figures"]:
            lines += ["", "## Notable Figures"]
            lines += [f"- {label}: {value}" for label, value, _ in res["figures"]]
        if self.market_analysis:
            lines += ["", "## Technical Analysis", self.market_analysis]
        lines += [
            "",
            f"(Targets extracted from page: {len(self.stage.overlay.targets)} targets)",
            f"(Items collected by spider: {len(grabbed)})",
            f"(Summary points: {len(res.get('points', []))})",
        ]
        return "\n".join(lines)

    def send_summary(self):
        if not self.summary_text:
            return
        out = Path("reader_results")
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"summary-{datetime.now():%Y%m%d-%H%M%S}.md"
        path.write_text(f"# Summary\n\n{self.summary_text}\n", encoding="utf-8")
        QApplication.clipboard().setText(self.summary_text)
        self.side.saved.setText(f"Saved: {path}\nCopied to clipboard.")

    # ── controls ─────────────────────────────────────────
    def _toggle_pause(self, checked: bool):
        self.stage.overlay.paused = checked
        self.pause_btn.setText("▶ Resume" if checked else "Pause")

    def stop_reading(self):
        if self.stage.overlay.active:
            self.stage.overlay.stop()
            self._on_walk_finished()

    def _set_speed(self, v: float):
        self.stage.overlay.speed = v


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("NEXUS SPIDER")
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(5, 8, 12))
    pal.setColor(QPalette.WindowText, QColor(215, 225, 235))
    app.setPalette(pal)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
