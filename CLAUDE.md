# CLAUDE.md

## What this is

rostok (BE2R Lab, ITMO; Zharkov, Chaikovskii, Osipov, Alshaowa, Borisov, Kolyubin, "Synergizing Morphological
Computation and Generative Design: Automatic Synthesis of Tendon-Driven Grippers", IROS 2024, arXiv 2410.07865):
a Python framework for generative design of linkage mechanisms. Mechanisms are graphs built with a graph grammar
(rule vocabulary of terminal/non-terminal nodes), converted to PyChrono 8 multibody models, evaluated in virtual
experiments with a weighted reward, and searched with Monte-Carlo Tree Search. The paper applies it to
underactuated tendon-driven grippers (palm + up to 4-6 fingers, each finger's tendon force brute-forced).
No neural networks. `jmoves/` (added 2025-01) is a separate, unrelated package (Pinocchio-based leg/jump
mechanism design) with its own Dockerfile and environment.

## Layout

- `rostok/graph_grammar/` - `GraphGrammar` (networkx DiGraph), nodes, rules, `RuleVocabulary`, mutation/crossover.
- `rostok/library/rule_sets/rulset_simple_fingers.py` - `create_rules(tendon=True)`: the paper's gripper grammar
  (Init, AddFinger[_N/_R/_RN/_P/_RP], Phalanx, Remove_FG, Terminal_* ...). `simple_designs.py` - hand-made designs
  (`get_two_link_three_finger`, `get_two_link_two_finger`, `get_three_link_one_finger` work; several
  `get_one_link_*` call `create_rules()` with a wrong unpacking and raise TypeError).
- `rostok/library/obj_grasp/objects.py` - object blueprints (box, ellipsoid, parametrized polyhedra, meshes).
- `rostok/block_builder_api|block_builder_chrono/`, `rostok/virtual_experiment/` - graph -> PyChrono bodies/joints.
- `rostok/simulation_chrono/simulation_scenario.py` - `GraspScenario` (object placed at the palm, gravity off,
  external disturbance forces, events), `rostok/criterion/` - events (contact, timeout, slip-out, grasp, ...) and
  criteria r1..r6 (`SimulationReward`, weights 3,1,1,1,1,5).
- `rostok/control_chrono/tendon_controller.py` - tendon (pulley) controller, forces per finger.
- `rostok/trajectory_optimizer/control_optimizer.py` - `TendonForceOptiVar`, `BruteForceOptimisation1D`
  (cartesian product of force variants per finger x objects, joblib multiprocessing; reward = sum of best per object).
- `rostok/pipeline/generate_grasper_cfgs.py` - dataclass configs and `create_reward_calulator`.
- `rostok/graph_generators/` - `SubStringDesignEnvironment`, `MCTS` (UCT), `MCTSManager` (checkpoints, plots).
- `app/` - the paper pipeline: `tendon_driven_cfg.py` (objects, sim/event/weight config), `tendon_graph_evaluators.py`
  (`evaluator_tendon_standart[_parallel]`, `mcts_hyper_default`), `mcts_run.py` (asks for a directory name on stdin,
  runs `mcts_runner.run_mcts`), `one_graph_simulation.py` (Irrlicht GUI).
- `tests/` - pytest; upstream CI runs only `tests/test_graph.py`.

## Build / run (upstream)

`conda env create -f environment.yml` (Python 3.10.8, `projectchrono::pychrono=8.*=py310_3292`, irrlicht 1.8.5),
`pip install -e .`, then `cd app && python mcts_run.py`. The root `Dockerfile` (Ubuntu 22.04 + Miniconda) is broken:
it copies a non-existent `environment_copy.yml` and then creates the env from `environment.yml` that was never copied.

## Known rot at HEAD (c75ea3a, 2025-01-20)

The "builder_update" merge moved `radius/length/material/density/offset` from `RevolveJointBlueprint` to a new
`RevolveJointBlueprintWithBody`, but `rulset_simple_fingers.create_rules()` still passes them, so every tendon
gripper (all of `app/`) fails with `TypeError: RevolveJointBlueprint.__init__() got an unexpected keyword argument
'offset'`. HEAD also changed `app/tendon_driven_cfg.py` (box 10x smaller, dt 5e-5, grasp/no-contact event times
15 s, longer than the 4.5 s simulation). `tests/test_evo_operators.py` and `tests/test_simstep.py` fail on API drift
(`add_design()` signature, `add_object`); `test_graph.py` and `test_ruleset.py` pass. The paper-era master commit
f5c5af4 (2024-08-02) runs.

## Docker (replication)

- `docker/Dockerfile.demo` - Ubuntu 22.04 (the py310_3292 `_core.so` needs glibc >= 2.32; the condaforge/miniforge3
  images are 20.04 and fail with a misleading "circular import" of `pychrono._core`), Miniforge 24.3.0-0 (conda-forge
  only), the upstream `environment_no_gui.yml` unchanged, HEAD installed editable in `/rostok`, and the paper-era
  source (GitHub archive of f5c5af4) in `/rostok_paper`. CPU only.
- `docker/demo.py` (CMD) - part A: `BruteForceOptimisation1D`-equivalent evaluation of the working library designs
  with the paper evaluator on the 3 paper objects (forces {10,15,20} N per finger), printing each sim and the
  r1..r6 decomposition of the best result per object; part B: the paper MCTS (`SubStringDesignEnvironment`,
  `MCTS(C=5)`, `max_number_rules=13`, 10 iterations per committed move) with a wall-time budget, printing every
  evaluated design. Ends with `[demo] RESULT: PASS|FAIL` (PASS = all sims/designs evaluated with non-zero reward).
  Env: `DEMO_DESIGNS`, `DEMO_WORKERS` [3], `DEMO_MCTS_MINUTES` [10], `DEMO_MCTS_FORCES` ["15"; paper "10,15,20"],
  `DEMO_SRC` [/rostok_paper].

```bash
docker build --network=host -f docker/Dockerfile.demo -t osrr/aimclub__rostok:demo .
docker run --rm --name osrr_rostok -e NVIDIA_VISIBLE_DEVICES=void --cpus=3 osrr/aimclub__rostok:demo
docker run --rm -e NVIDIA_VISIBLE_DEVICES=void osrr/aimclub__rostok:demo pytest -q tests/test_graph.py tests/test_ruleset.py
```
- `docker/probe_force_after_grasp.py` - part A again, but with the random disturbance force activated by `EventGrasp`
  (as the paper text describes) instead of from t=0 (as `app/tendon_driven_cfg.py` does):
  `docker run --rm -e NVIDIA_VISIBLE_DEVICES=void --cpus=3 osrr/aimclub__rostok:demo python /rostok/docker/probe_force_after_grasp.py`
