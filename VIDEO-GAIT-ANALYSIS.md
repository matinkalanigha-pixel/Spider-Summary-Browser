# Reference Video Gait Analysis — v0.39

This note records the visual observations used for the v0.39 gait changes. The reference shows a graphical spider moving over page content; the reconstruction follows the visible motion of that model rather than claiming biomechanical measurements of a real spider.

## Main observations

1. Eight legs extend from both sides of the body. Each leg has a visible knee bend and a separate angle at the distal section.
2. The front pair reaches beyond the front of the chassis, while the rear pair extends behind it.
3. The four middle legs sit between the outer pairs and retain a wide stance.
4. Leg shape changes during locomotion: a foot lifts, the joints fold, and the foot lands at a new position.
5. Leg movement is staggered rather than perfectly simultaneous, creating a short travelling wave.
6. The body can lean slightly while moving, and the hip pivots follow the body orientation.

## Implementation

- Two alternating diagonal groups of four legs are used.
- Within each group, step initiation is staggered from rear to front.
- Each foot target is constrained to the reachable range of the two main links.
- A two-link inverse-kinematics solver selects an outward-facing knee.
- The distal section has a separate tarsal joint.
- The lift arc uses a half-sine curve; horizontal movement uses eased interpolation.
- The body advances gradually through the viewport while scanning the page.

## Validation

The geometry and extraction unit tests pass. A live Qt animation test was not performed in the build environment because PySide6/QtWebEngine is not installed there. Final timing and visual behavior should be checked on the target desktop.
