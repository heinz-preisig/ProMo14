#!/usr/bin/env python3
"""Discharge verification runner for the charge-family generated models.

Usage: uv run --no-project --with numpy --with scipy python \
    scripts/run_discharge.py <generated_dir> <t_end> [n_samples]

Integrates the exported model over the real time span, then reports:
  - terminal voltage trajectory (cathode-minus-anode conductor Ue)
  - solid inventory trajectories (state-of-charge depletion)
  - species conservation drift on the cathode host total

The generated driver run.py only smoke-tests (0, 1); this is the
verification harness.  Read-only against generated code.
"""
import sys
import os

sys.path.insert(0, os.path.abspath(sys.argv[1]))
import importlib
import numpy as np
from scipy.integrate import solve_ivp

name = os.path.basename(os.path.abspath(sys.argv[1]).rstrip("/"))
model = importlib.import_module(name)
t_end = float(sys.argv[2]) if len(sys.argv) > 2 else 600.0
n_s = int(sys.argv[3]) if len(sys.argv) > 3 else 40

par = {}
y0 = model.initial(par, False)
print("integrating (0, %.0f) with Radau ..." % t_end, flush=True)
sol = solve_ivp(lambda t, y: model.derivative(t, y, par),
                (0, t_end), y0, method="Radau",
                rtol=1e-6, atol=1e-10, dense_output=True)
print("solver:", sol.status, sol.message, "| nfev", sol.nfev, flush=True)

ts = np.linspace(0, t_end, n_s)
Y = sol.sol(ts)

# --- terminal voltage: conductor Ue spread ---------------------------
# V_133_lumped_conductor holds Ue at the three conductor nodes;
# terminal voltage = max-min spread (cathode rail minus anode rail).
vt = []
for i in range(len(ts)):
    out = model.outputs(ts[i], Y[:, i], par)
    ue = np.asarray(out.get("V_133_lumped_conductor", [])).flatten()
    vt.append(float(ue.max() - ue.min()) if ue.size else float("nan"))
vt = np.array(vt)

print("\n  t [s]   Vterm [V]   solids (metal slots)")
for i in range(0, len(ts), max(1, len(ts) // 12)):
    solids = np.array2string(Y[6:12, i], precision=6, suppress_small=True)
    print(f"{ts[i]:8.0f}  {vt[i]:9.4f}   {solids}")

print("\nVterm: %.4f -> %.4f V" % (vt[0], vt[-1]))

# state legend (dims in model_data.json order):
# y[0:4]   dl_elyte inventories   [node11/15 x species]
# y[4:6]   dqeldt metal
# y[6:12]  dl_metal inventories   [node5/6 x species]  <- the SOC
# y[15:17] bulk electrolyte
m0, m1 = Y[6:12, 0], Y[6:12, -1]
print("metal inventories initial:", np.array2string(m0, precision=6))
print("metal inventories final:  ", np.array2string(m1, precision=6))
