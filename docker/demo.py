"""Headless replication demo for rostok (IROS 2024, tendon-driven gripper generative design).

Part A  - virtual experiment + reward (paper Sec. III-C/D): library tendon-driven gripper
          designs are simulated in PyChrono grasping the paper's object set (box,
          trapezohedron, ellipsoid; app/tendon_driven_cfg.py) with the paper's settings
          (paper-era config: dt = 5e-4 s, 4.5 s, gravity off, random disturbance force).
          The tendon force of every finger is brute-forced over {10, 15, 20} N, the best
          reward per object is kept and summed (BruteForceOptimisation1D), exactly as the
          upstream evaluator_tendon_standart does.  Partial criteria r1..r6 are printed
          (weights 3,1,1,1,1,5, max 12 per object).
Part B  - the paper's graph-grammar MCTS design search (paper Sec. II-C, app/mcts_run.py:
          same evaluator and MCTSCfg defaults) stopped after a wall-time budget; every
          evaluated gripper is printed.  A full search took the authors 2 days on 12 cores.

Environment variables:
  DEMO_DESIGNS   comma list of designs from rostok.library.rule_sets.simple_designs
                 (default: get_two_link_three_finger,get_two_link_two_finger,get_three_link_one_finger)
  DEMO_WORKERS   parallel simulation processes (default 3)
  DEMO_MCTS_MINUTES  wall-time budget of the MCTS search in part B (default 10, 0 = skip)
  DEMO_MCTS_FORCES  tendon force variants per finger during the search (default "15";
                 the paper uses "10,15,20")
  DEMO_SRC       rostok source tree (default /rostok_paper = commit f5c5af4; /rostok = HEAD)
"""
import os
import sys
import time
import multiprocessing as mp
from itertools import product

import numpy as np

# Source tree to use: /rostok_paper (commit f5c5af4, the last master commit before the
# conference; HEAD's "builder_update" merge broke the tendon rule set) or /rostok (HEAD).
SRC = os.environ.get("DEMO_SRC", "/rostok_paper")
sys.path.insert(0, os.path.join(SRC, "app"))
sys.path.insert(0, SRC)
os.chdir(SRC) if os.path.isdir(SRC) else None

import tendon_graph_evaluators as tge  # noqa: E402  (upstream app/ config)
import rostok.library.rule_sets.simple_designs as designs  # noqa: E402

EVAL = tge.evaluator_tendon_standart
VARIANTS = list(EVAL.variants)
CRIT = ["r1 time", "r2 links", "r3 force", "r4 COG", "r5 grasp_t", "r6 final_pos"]


def one_run(args):
    design_name, x, sim_idx = args
    np.random.seed(abs(hash((design_name, tuple(x), sim_idx))) % 2**31)
    graph = getattr(designs, design_name)()
    sim = EVAL.simulation_scenario[sim_idx]
    prep = EVAL.prepare_reward
    control = prep.x_to_control_params(graph, list(x))
    start = prep.build_starting_positions(graph)
    t0 = time.time()
    simout = sim.run_simulation(graph, control, start, False)
    partial = prep.rewarder.calculate_reward(simout, partial=True)
    total = prep.rewarder.calculate_reward(simout)
    return design_name, tuple(x), sim_idx, partial, float(total), time.time() - t0


def obj_name(sim):
    s = str(sim.grasp_object_callback)
    return s


def part_a(design_names, workers):
    import rostok
    print(f"[demo] rostok source: {os.path.dirname(os.path.dirname(rostok.__file__))}")
    print("=" * 78)
    print("[demo] Part A: virtual grasping experiments + reward (paper config)")
    sims = EVAL.simulation_scenario
    print(f"[demo] objects: {len(sims)}; tendon force variants per finger: {VARIANTS}; "
          f"dt={sims[0].step_length}, T={sims[0].simulation_length}s")
    jobs = []
    for d in design_names:
        g = getattr(designs, d)()
        n_f = len(EVAL.prepare_reward.bound_parameters(g, (0, 1)))
        combos = list(product(VARIANTS, repeat=n_f))
        print(f"[demo] design {d}: {len(g.nodes)} nodes, {n_f} finger(s) -> "
              f"{len(combos)} force combos x {len(sims)} objects = {len(combos) * len(sims)} sims")
        jobs += [(d, c, i) for c in combos for i in range(len(sims))]
    t0 = time.time()
    with mp.get_context("fork").Pool(workers) as pool:
        results = []
        for k, r in enumerate(pool.imap_unordered(one_run, jobs), 1):
            results.append(r)
            d, x, i, partial, tot, dt = r
            print(f"[sim {k:3d}/{len(jobs)}] {d:30s} obj{i} F={list(x)} reward={tot:6.3f} "
                  f"partial={partial} ({dt:.1f}s)", flush=True)
    print(f"[demo] Part A wall time {time.time() - t0:.0f}s")

    summary = {}
    for d in design_names:
        total = 0.0
        print("-" * 78)
        print(f"[demo] design {d}")
        for i, sim in enumerate(sims):
            rs = [r for r in results if r[0] == d and r[2] == i]
            best = max(rs, key=lambda r: r[4])
            total += best[4]
            p = best[3]
            kind = ("secure grasp, held under external force" if best[4] >= 9 else
                    "grasped, lost under external force" if best[4] >= 5 else
                    "touched only (contact, no grasp event)" if best[4] > 0.05 else "no contact")
            print(f"  object {i} ({obj_name(sim)[:60]}): best F={list(best[1])} "
                  f"reward={best[4]:.3f} -> {kind}")
            print("     decomposition: " + " + ".join(
                f"{w:g}*{v:.2f}" for w, v in zip(EVAL.prepare_reward.rewarder.weights, p)))
        summary[d] = total
        print(f"  design reward (sum of best per object, max 36): {total:.3f}")
    return summary


def part_b(minutes, workers):
    """Paper's MCTS design search (app/mcts_run.py: evaluator_tendon_standart_parallel,
    MCTSCfg defaults C=5, base_iteration=10, max_number_rules=13), stopped after a wall-time
    budget instead of running for 2 days.  Every evaluated terminal gripper is printed."""
    print("=" * 78)
    print(f"[demo] Part B: graph-grammar MCTS search with the paper's evaluator, "
          f"budget {minutes:g} min, {workers} workers")
    from rostok.graph_generators.environments.design_environment import SubStringDesignEnvironment
    from rostok.graph_generators.search_algorithms.mcts import MCTS
    from rostok.graph_grammar.node import GraphGrammar
    from rostok.library.rule_sets.rulset_simple_fingers import create_rules

    ev = tge.evaluator_tendon_standart_parallel
    ev.num_cpu_workers = workers
    # The paper brute-forces 3 tendon forces per finger (3^n_fingers x 3 sims per design; a
    # random 6-finger rollout needs 2187 sims, ~35 min on 3 cores).  Within a demo budget the
    # force set is reduced (DEMO_MCTS_FORCES, default "15"); "10,15,20" restores the paper's.
    ev.variants = [float(f) for f in os.environ.get("DEMO_MCTS_FORCES", "15").split(",")]
    print(f"[demo] tendon force variants per finger in the search: {ev.variants}")
    hyper = tge.mcts_hyper_default
    log = []
    t0 = time.time()
    orig = ev.calculate_reward

    def logged(graph):
        t1 = time.time()
        res = orig(graph)
        n_f = len(ev.prepare_reward.bound_parameters(graph, (0, 1)))
        log.append((res[0], n_f, len(graph.nodes)))
        print(f"[mcts-eval {len(log):3d}] t={time.time() - t0:6.0f}s fingers={n_f} nodes={len(graph.nodes)} "
              f"reward={res[0]:.3f} best_F={res[1]} ({time.time() - t1:.0f}s)", flush=True)
        return res

    ev.calculate_reward = logged
    rules = create_rules()
    env = SubStringDesignEnvironment(rules, ev, hyper.max_number_rules, GraphGrammar(), 0)
    mcts = MCTS(env, hyper.C)
    state = env.initial_state
    terminal = env.is_terminal_state(state)[0]
    budget = minutes * 60
    it = moves = 0
    while not terminal and time.time() - t0 < budget:
        for _ in range(hyper.base_iteration):
            mcts.search(state, num_actions=hyper.max_number_sim_per_step)
            it += 1
            if time.time() - t0 >= budget:
                break
        if time.time() - t0 >= budget:
            break
        pi = mcts.get_policy_by_Q(state)
        a = max(env.actions, key=lambda x: pi[x])
        state, _, terminal, _ = env.next_state(state, a)
        moves += 1
        print(f"[mcts] move {moves}: rule {env.action2rule[a]}, V={mcts.get_data_state(state)['V']:.3f}",
              flush=True)
    rewards = [r for r, _, _ in log]
    print(f"[mcts] {it} search iterations, {moves} committed moves, {len(log)} designs evaluated "
          f"in {time.time() - t0:.0f}s")
    if rewards:
        k = max(1, len(rewards) // 2)
        print(f"[mcts] best reward {max(rewards):.3f} / 36; mean first half "
              f"{np.mean(rewards[:k]):.3f}, mean second half {np.mean(rewards[k:]) if rewards[k:] else float('nan'):.3f}")
        best = sorted(env.terminal_states.items(), key=lambda kv: -kv[1][0])[:3]
        for s_, (r_, x_) in best:
            g_ = env.state2graph[s_]
            print(f"[mcts] top design reward={r_:.3f} forces={x_} nodes="
                  f"{sorted(g_.get_node_by_id(n).label for n in g_.nodes)}")
    return len(log), (max(rewards) if rewards else 0.0)


def main():
    names = os.environ.get("DEMO_DESIGNS",
                           "get_two_link_three_finger,get_two_link_two_finger,get_three_link_one_finger").split(",")
    workers = int(os.environ.get("DEMO_WORKERS", "3"))
    minutes = float(os.environ.get("DEMO_MCTS_MINUTES", "10"))
    summary = part_a(names, workers) if names != [""] else {}
    ok = all(v > 0 for v in summary.values())
    if minutes > 0:
        n_eval, best = part_b(minutes, workers)
        ok = ok and n_eval > 0 and best > 0
    print("=" * 78)
    for d, v in summary.items():
        print(f"[demo] {d}: reward {v:.3f} / 36")
    print(f"[demo] RESULT: {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
