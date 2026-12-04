#!/usr/bin/env python3
"""aa-fv3 discharge analysis — per-shell reaction-zone tracking.

State layout (model_data.json): metal inventories y[12:24] as
(4,3): rows [shell1 inner, shell2 mid, anode, shell3 outer],
species columns [MnO2, MnOOH, Zn].
"""
import sys, os
sys.path.insert(0, os.path.abspath("data/generated/aa_fv3___finite_volume_radial_cathode_chain__3_shells_"))
import numpy as np
from scipy.integrate import solve_ivp
import aa_fv3___finite_volume_radial_cathode_chain__3_shells_ as model

t_end = float(sys.argv[1]) if len(sys.argv) > 1 else 4200.0
y0 = model.initial({}, False)
print("integrating (0, %.0f) ..." % t_end, flush=True)
sol = solve_ivp(lambda t, y: model.derivative(t, y, {}), (0, t_end), y0,
                method="Radau", rtol=1e-6, atol=1e-10, dense_output=True)
print("solver:", sol.status, "nfev", sol.nfev, flush=True)

ts = np.linspace(0, t_end, 14)
print("\n  t    Vterm   MnO2 consumption % per shell (inner/mid/outer)")
init = y0[12:24].reshape(4, 3)
for tt in ts:
    y = sol.sol(tt)
    out = model.outputs(float(tt), y, {})
    ue = np.asarray(out.get("V_133_lumped_conductor", [])).flatten()
    vt = ue.max() - ue.min()
    met = y[12:24].reshape(4, 3)
    used = []
    for row, r0 in ((0, init[0]), (1, init[1]), (3, init[3])):
        tot0 = r0[0] + r0[1]
        consumed = (r0[0] - met[row][0])
        used.append(100.0 * consumed / tot0 if tot0 else 0.0)
    print(f"{tt:6.0f}  {vt:6.3f}   {used[0]:6.2f} {used[1]:6.2f} {used[2]:6.2f}")

yf = sol.sol(t_end)
met = yf[12:24].reshape(4, 3)
print("\nfinal host conservation per shell (should be constant):")
for row, nm in ((0, "shell1"), (1, "shell2"), (3, "shell3")):
    print(f"  {nm}: MnO2+MnOOH {met[row][0]+met[row][1]:.6f} vs init {init[row][0]+init[row][1]:.6f}")
print(f"zn: {yf[20]:.5f} vs init {y0[20]:.5f}")
