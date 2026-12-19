import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from spider_kinematics import (  # noqa: E402
    FEMUR, TIBIA, OUTER_FEMUR, OUTER_TIBIA, HIP_ROW_Y,
    leg_joint_points, leg_side_row, hip_local, walking_foothold_xy,
    coxa_world, joint_angle,
)


class SpiderKinematicsTests(unittest.TestCase):
    def _body_hip(self, index, body=(360.0, 300.0), angle=0.0, scale=1.0):
        side, row = leg_side_row(index)
        lx, ly = hip_local(side, row, 34.0, scale)
        a = math.radians(angle)
        hip = (body[0] + lx * math.cos(a) - ly * math.sin(a),
               body[1] + lx * math.sin(a) + ly * math.cos(a))
        return side, row, hip

    def test_all_eight_legs_stay_inside_two_link_reach(self):
        for body_x in (-150, -70, 0, 70, 150):
            for angle in (-30, -15, 0, 15, 30):
                for phase in (0.0, 1.2, 2.8, 4.9):
                    body = (360.0 + body_x, 300.0)
                    for i in range(8):
                        side, row, hip = self._body_hip(i, body, angle)
                        coxa = coxa_world(hip, side, row, angle)
                        foot = walking_foothold_xy(
                            i, body[0], body[1], phase, 720.0, 0.0, 640.0,
                            None, angle, 34.0, 1.0,
                        )
                        d = math.dist(coxa, foot)
                        links = (OUTER_FEMUR, OUTER_TIBIA) if row in (0, 3) else (FEMUR, TIBIA)
                        self.assertGreaterEqual(d, abs(links[0] - links[1]) + 8.0 - 1e-6)
                        self.assertLessEqual(d, sum(links) - 10.0 + 1e-6)

    def test_each_leg_has_bent_knee_and_tarsus_in_stance(self):
        for i in range(8):
            side, row, hip = self._body_hip(i)
            foot = walking_foothold_xy(i, 360, 300, 0.0, 720, 0, 640)
            points = leg_joint_points(hip, foot, side, row)
            self.assertEqual(len(points), 5)
            knee_angle = joint_angle(points[1], points[2], points[3])
            ankle_angle = joint_angle(points[2], points[3], points[4])
            self.assertGreater(knee_angle, 70.0, (i, knee_angle))
            self.assertLess(knee_angle, 145.0, (i, knee_angle))
            self.assertGreater(ankle_angle, 100.0, (i, ankle_angle))
            self.assertLess(ankle_angle, 170.0, (i, ankle_angle))

    def test_rear_and_front_outer_legs_have_comparable_knee_angles(self):
        angles = []
        for i in (0, 3, 4, 7):
            side, row, hip = self._body_hip(i)
            foot = walking_foothold_xy(i, 360, 300, 0.0, 720, 0, 640)
            p = leg_joint_points(hip, foot, side, row)
            angles.append(joint_angle(p[1], p[2], p[3]))
        self.assertLess(max(angles) - min(angles), 20.0, angles)

    def test_front_and_rear_feet_extend_beyond_chassis(self):
        body = (360.0, 300.0)
        for i in (0, 3, 4, 7):
            foot = walking_foothold_xy(i, *body, 0.0, 720, 0, 640)
            row = i % 4
            if row == 0:
                self.assertGreater(foot[1], body[1] + HIP_ROW_Y[0])
            else:
                self.assertLess(foot[1], body[1] + HIP_ROW_Y[3])

    def test_left_right_stance_is_mirrored_without_focus_bias(self):
        body = (360.0, 300.0)
        for row in range(4):
            left = walking_foothold_xy(row, *body, 1.1, 720, 0, 640)
            right = walking_foothold_xy(row + 4, *body, 1.1, 720, 0, 640)
            self.assertAlmostEqual(left[0] + right[0], 2 * body[0], delta=1.0)
            self.assertAlmostEqual(left[1], right[1], delta=1e-6)

    def test_swing_phase_changes_joint_pose(self):
        for i in range(8):
            side, row, hip = self._body_hip(i)
            foot = walking_foothold_xy(i, 360, 300, 0.0, 720, 0, 640)
            stance = leg_joint_points(hip, foot, side, row, 0.0, None)
            lifted_foot = (foot[0], foot[1] - 32.0)
            swing = leg_joint_points(hip, lifted_foot, side, row, 0.0, 0.5)
            self.assertGreater(math.dist(stance[2], swing[2]), 3.0)
            self.assertGreater(math.dist(stance[3], swing[3]), 3.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
