---
venue: IROS
year: 2024
repo: aimclub__rostok
url: https://github.com/aimclub/rostok
commit: c75ea3a
paper: "Synergizing Morphological Computation and Generative Design: Automatic Synthesis of Tendon-Driven Grippers"
languages: Python, Jupyter Notebook
ros: none
upstream_docker: Dockerfile broken (COPY of missing environment_copy.yml; env file never copied)
replication_files: CLAUDE.md, docker/Dockerfile.demo, docker/demo.py, docker/probe_force_after_grasp.py
base_image: ubuntu:22.04 (+ Miniforge 24.3.0-0)
gpu_required: "no"
data: synthetic (object primitives defined in the code)
demo: "paper-era code (f5c5af4): PyChrono virtual grasping experiments + 6-criterion reward for 3 library tendon grippers on the paper's 3 objects (forces 10/15/20 N brute-forced), then the paper's graph-grammar MCTS design search for 10 min"
run_command: docker build --network=host -f docker/Dockerfile.demo -t osrr/aimclub__rostok:demo . && docker run --rm --name osrr_rostok -e NVIDIA_VISIBLE_DEVICES=void --cpus=3 osrr/aimclub__rostok:demo
result: partial
result_detail: "pipeline runs (117 sims in 39 s; MCTS 269 designs in 10 min, PASS), but with the released config no design grasps: best per-object reward 3.0 (touch only) vs paper ~10.5 (secure grasp); with the disturbance force delayed until the grasp event (paper text) library designs reach ~6 per object (grasped, lost under force), r2..r5 close to the paper's example; HEAD code broken (TypeError)"
fixes: "own Dockerfile (upstream one copies a missing file); Ubuntu 22.04 base because pychrono py310_3292 needs glibc 2.32 (miniforge3 20.04 image gives a misleading circular-import error); demo runs paper-era commit f5c5af4 fetched as GitHub archive because HEAD's builder_update merge breaks create_rules (unexpected kwarg offset); headless driver replaces mcts_run.py (stdin prompt, Irrlicht); MCTS force variants reduced to {15} N for a 10-min budget"
image_size: 5.2 GB
build_minutes: 5
work_minutes: 130
date: "2026-12-10"
---

## Summary

rostok is ITMO's Python framework for generative design of linkage mechanisms: a graph grammar generates
mechanism graphs, each graph is turned into a PyChrono 8 multibody model, virtual grasping experiments give a
weighted reward (6 criteria), and MCTS searches the grammar tree. The IROS 2024 paper applies it to
underactuated tendon-driven grippers. No neural networks are involved.

The upstream Dockerfile cannot build, and the HEAD commit (c75ea3a, Jan 2025) cannot build any tendon gripper.
I wrote a CPU-only image from the upstream `environment_no_gui.yml`, with the pinned PyChrono 8 build py310_3292,
which is still on the projectchrono channel. Because HEAD is broken, the demo runs the last master commit before
the conference (f5c5af4, 2024-08-02), downloaded into the image. The whole pipeline works: virtual experiments,
reward, brute-force force optimisation, and MCTS. The search finds designs that touch all three objects, and its
mean reward rises during the search.

None of the designs grasped anything with the released configuration. The paper's best per-object reward is about
10.5 (secure grasp that survives the disturbance force). The released `app/tendon_driven_cfg.py` applies a random
10 N disturbance force from t = 0, while the paper says the force is applied after the grasp. With the force
delayed until the grasp event, the library designs grasp the box and the ellipsoid with about 6 per object. That
matches the paper's middle category ("grasped, but could not handle the external force"), and the partial criteria
are close to the paper's worked example. No released design or search result reaches about 10, and the authors'
2-day, 12-core search cannot be reproduced in the time box. Result: `partial`.

## Repository

- `rostok/`: the framework (graph grammar, Chrono builders, `GraspScenario`, events and criteria, tendon controller,
  `BruteForceOptimisation1D`, `SubStringDesignEnvironment`, `MCTS`, `MCTSManager`).
- `app/`: the paper pipeline. `tendon_driven_cfg.py` holds the objects (box 0.14x0.19x0.28 m, trapezohedron,
  ellipsoid), the simulation (dt 5e-4 s, 4.5 s, gravity off, random force 10 N), the events and the weights (3, 1, 1,
  1, 1, 5). `tendon_graph_evaluators.py` defines `evaluator_tendon_standart[_parallel]` (forces {10, 15, 20} N per
  finger). `mcts_run.py` reads a directory name from stdin, and `one_graph_simulation.py` needs the Irrlicht GUI.
- `jmoves/`: an unrelated, later package (Pinocchio leg design) with its own Dockerfile. Not part of this paper.
- No saved search results, top designs or trained data are released. The paper's Fig. 5 grippers are not in the
  repository.
- Git history: 1196 commits. No blob is over 100 MB.

## Steps

1. Read the README (Russian/English), the environments, `app/` and the paper (arXiv 2410.07865 PDF from the
   OSRR folder). Paper: rewards of about 10.5 per object mean a secure grasp under external force, about 6 means
   grasped but lost, about 3 means touch only. Example: r = 3·1 + 0.31 + 0.36 + 0.96 + 0.77 + 5·0.95 = 10.46.
   The full search took 2 days on an i9 with 12 cores.
2. I built the upstream `Dockerfile` (log `build_upstream.log`) and it failed:
   `COPY environment_copy.yml .: "/environment_copy.yml": not found`. Even with that file present, it runs
   `conda env create -f environment.yml` on a file it never copied.
3. Wrote `docker/Dockerfile.demo` on `condaforge/miniforge3:24.3.0-0` with the upstream `environment_no_gui.yml`
   (pychrono `8.*=py310_3292` is still on the projectchrono channel). The env solved, but
   `import pychrono` failed with `ImportError: cannot import name '_core' from partially initialized module`.
   Importing `_core.so` directly showed the real cause: ``GLIBC_2.32' not found`` (that image is Ubuntu 20.04).
   I switched to `ubuntu:22.04` plus the Miniforge 24.3.0-0 installer. Import OK, image 5.2 GB, about 4 minutes of
   build.
4. At HEAD, every gripper design failed with
   `TypeError: RevolveJointBlueprint.__init__() got an unexpected keyword argument 'offset'`. The 2025-01
   `builder_update` merge moved those fields to `RevolveJointBlueprintWithBody`, but `rulset_simple_fingers.py` was
   not updated. HEAD also rewrote `app/tendon_driven_cfg.py`: box 10x smaller, dt 5e-5, grasp and no-contact event
   times of 15 s, longer than the 4.5 s simulation. HEAD `pytest tests`: 2 passed (test_graph, test_ruleset) and 3
   failed on API drift (`add_design()` missing `control_parameters`, no `add_object`). Upstream CI runs only
   `test_graph.py`.
5. I cloned the full history into scratch. The first-parent master before the merge is f5c5af4 (2024-08-02,
   "update env yml"); between f5c5af4 and 7ad4424, `rostok/` and `app/` are unchanged. The Dockerfile downloads that
   commit's GitHub archive into `/rostok_paper`, and `docker/demo.py` uses it by default (`DEMO_SRC`). A single
   simulation takes 0.5 to 5 s.
6. Part A (library designs): only `get_two_link_three_finger`, `get_two_link_two_finger` and
   `get_three_link_one_finger` build. The `get_one_link_*` designs fail with
   `cannot unpack non-iterable RuleVocabulary`. No design grasps; the best per-object reward is r1 only (3.003 means
   contact kept until the 1.5 s grasp limit, with no grasp event).
7. Part B (MCTS): a random 6-finger rollout with the paper's 3 forces per finger needs 3^6 x 3 = 2187 sims, about 35
   minutes on 3 cores for one design. I wrote a headless driver: the same evaluator, `MCTSCfg()` defaults (C = 5, 10
   iterations per committed move, 13 non-terminal rules) and a wall-time budget. The search uses one force per
   finger (15 N) by default (`DEMO_MCTS_FORCES`).
   - 20-minute run: 318 designs in 695 s, best 9.273 out of 36, mean reward 1.93 in the first half and 3.87 in the
     second.
   - An accidental run with the full forces {10, 15, 20} evaluated 2 designs in 5 minutes. One scored 11.614 out of
     36, still below one grasp per object.
8. Probe (`docker/probe_force_after_grasp.py`): I made `RandomForces` start on `EventGrasp`
   (`set_activation_by_event`, an existing API) instead of at t = 0. Then two of the three library designs grasp the
   box and the ellipsoid (about 6 per object). r6 (final position after the force) stays 0, so no design holds under
   the disturbance force.

## Result

Final default run (`demo_final.log`), excerpt:

```
[demo] rostok source: /rostok_paper
[demo] objects: 3; tendon force variants per finger: [10, 15, 20]; dt=0.0005, T=4.5s
[demo] design get_two_link_three_finger: 24 nodes, 3 finger(s) -> 27 force combos x 3 objects = 81 sims
[demo] Part A wall time 39s
[demo] design get_three_link_one_finger
  object 1 (...ConvexHull...): best F=[10] reward=3.003 -> touched only (contact, no grasp event)
     decomposition: 3*1.00 + 1*0.00 + 1*0.00 + 1*0.00 + 1*0.00 + 5*0.00
  design reward (sum of best per object, max 36): 6.813
[demo] Part B: graph-grammar MCTS search with the paper's evaluator, budget 10 min, 3 workers
[mcts] 269 search iterations, 26 committed moves, 269 designs evaluated in 604s
[mcts] best reward 9.009 / 36; mean first half 2.100, mean second half 2.475
[demo] get_two_link_three_finger: reward 4.740 / 36
[demo] get_two_link_two_finger: reward 4.020 / 36
[demo] get_three_link_one_finger: reward 6.813 / 36
[demo] RESULT: PASS
```

Probe with the force started at the grasp event (`probe.log`):

```
[demo] design get_two_link_two_finger
  object 0 (Box 0.14x0.19x0.28): best F=[15, 15] reward=6.060 -> grasped, lost under external force
     decomposition: 3*1.00 + 1*0.29 + 1*0.95 + 1*0.96 + 1*0.86 + 5*0.00
  object 2 (Ellipsoid): best F=[10, 10] reward=6.160 -> grasped, lost under external force
  design reward (sum of best per object, max 36): 12.946
[demo] design get_two_link_three_finger ... design reward 13.119   (box 5.874, ellipsoid 5.958)
```

Comparison with the paper:

| Measure | Paper | Replication |
|---|---|---|
| Best per-object reward | About 10.5 (Fig. 5) | 3.0 (released config); 6.16 (force started at grasp) |
| Partial criteria r2..r5 | 0.31 / 0.36 / 0.96 / 0.77 | 0.29 / 0.95 / 0.96 / 0.86 (r3, force spread, differs) |
| r6, final position under force | 0.95 | 0 |
| MCTS reward rising over iterations (Fig. 9) | Yes | Mean rises 1.93 to 3.87 in 20 min, plateau at 3 x 3.0 |

## How to reproduce

```bash
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/aimclub__rostok.git
cd aimclub__rostok
docker build --network=host -f docker/Dockerfile.demo -t osrr/aimclub__rostok:demo .
docker run --rm --name osrr_rostok -e NVIDIA_VISIBLE_DEVICES=void --cpus=3 osrr/aimclub__rostok:demo
# longer / paper-faithful search: -e DEMO_MCTS_MINUTES=120 -e DEMO_MCTS_FORCES=10,15,20 -e DEMO_WORKERS=12
docker run --rm -e NVIDIA_VISIBLE_DEVICES=void --cpus=3 osrr/aimclub__rostok:demo python /rostok/docker/probe_force_after_grasp.py
docker run --rm -e NVIDIA_VISIBLE_DEVICES=void osrr/aimclub__rostok:demo pytest -q tests/test_graph.py tests/test_ruleset.py
```

`--network=host` is only needed on hosts where the Docker bridge stalls large downloads.

## Limitations / notes

- The released configuration starts the 10 N random disturbance at t = 0 (`RandomForces(amp, 100, 0)`). With it,
  a grasp event (object at rest relative to the gripper) almost never fires, so rewards stay at or below 3 per
  object. The paper describes the force as applied after the grasp. The probe follows the paper's description, but
  the authors' exact settings for the paper are unknown.
- The objects in the code (box, trapezohedron, ellipsoid) differ from the paper's Fig. 5 set (box, ellipsoid,
  trapezohedron, dipyramid, cylinder). There are no released designs, MCTS checkpoints or search logs, so the
  paper's best grippers and their about 10.5 rewards cannot be checked directly.
- The 10-minute MCTS on 3 cores, with one force per finger, is a smoke test of the search. The paper's search ran
  for 2 days on 12 cores with 3 forces per finger.
- The disturbance force is random and unseeded upstream, so Part A rewards vary between runs. Over several runs,
  the best per object was 3.0 with the released config and about 6 with the probe.
- HEAD (`DEMO_SRC=/rostok`) fails with `TypeError ... unexpected keyword argument 'offset'`. Two of HEAD's four test
  files fail on API drift.
- The GUI (Irrlicht) visualisation and `jmoves/` were not exercised. CPU only; no GPU path exists.
