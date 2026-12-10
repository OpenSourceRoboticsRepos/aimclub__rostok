# Probe (not part of the demo): activate the random disturbance only after EventGrasp,
# as the paper text describes, instead of from t=0 as in app/tendon_driven_cfg.py.
import os, sys
sys.path.insert(0, "/rostok_paper/app"); sys.path.insert(0, "/rostok_paper")
import tendon_driven_cfg as cfg
from rostok.criterion.simulation_flags import EventGrasp
for f in cfg.rand_null_force.force_controller:
    if type(f).__name__ == "RandomForces":
        f.set_activation_by_event(EventGrasp)
        print("RandomForces now activated by EventGrasp")
sys.path.insert(0, "/rostok/docker")
import demo
demo.part_a(os.environ.get("DEMO_DESIGNS", "get_two_link_three_finger,get_two_link_two_finger,get_three_link_one_finger").split(","), 3)
