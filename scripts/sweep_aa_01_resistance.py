#!/usr/bin/env python3
"""aa_01 calibration sweep — replicate the Part VIII test design.

Constant-resistance discharges at the paper's external resistances
(3.9 / 24 / 62 ohm, Gel = 1/R on the lamp node).  For each: PUT the
lamp value, re-export, integrate, report initial loaded voltage,
in-window delivered charge, and the MnO2 consumption.

Usage: python3 scripts/sweep_aa_01_resistance.py [t_end]
Requires the backend up; runs sequentially (minutes per decade of
t_end — Radau on a stiff system).
"""
import json
import subprocess
import sys
import urllib.request
import urllib.parse

BASE = "http://localhost:8000"
LIB = "https://w3id.org/promo/library"
M = "https://w3id.org/promo/model-aa-01"
G = urllib.parse.quote(M, safe="")
T_END = float(sys.argv[1]) if len(sys.argv) > 1 else 7200.0

MODEL_DIR = "data/generated/aa_01___lumped_AA_alkaline_cell__charge_07_clone_"
MODNAME = "aa_01___lumped_AA_alkaline_cell__charge_07_clone_"


def put(var_iri, cells):
    body = {"variable": var_iri, "values": cells}
    r = urllib.request.Request(
        f"{BASE}/api/instantiate/values?graph={G}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="PUT")
    urllib.request.urlopen(r)


def export():
    r = urllib.request.Request(
        f"{BASE}/api/instantiate/code/export?graph={G}&target=python",
        data=json.dumps({"name": "aa_01"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(r)


RUNNER = '''
import sys, os
sys.path.insert(0, os.path.abspath("@DIR@"))
import numpy as np
from scipy.integrate import solve_ivp
import @MOD@ as model
y0 = model.initial({}, False)
sol = solve_ivp(lambda t,y: model.derivative(t,y,{}), (0,@TEND@), y0,
                method="Radau", rtol=1e-6, atol=1e-10, dense_output=True)
ts = np.linspace(0, @TEND@, 25)
vt = []
for tt in ts:
    y = sol.sol(tt)
    out = model.outputs(float(tt), y, {})
    ue = np.asarray(out.get("V_133_lumped_conductor", [])).flatten()
    vt.append(ue.max() - ue.min())
vt = np.array(vt)
gel = @GEL@
cur = vt * gel
q = np.trapezoid(cur, ts) if hasattr(np, "trapezoid") else np.trapz(cur, ts)
yf = sol.sol(@TEND@)
print("solver", sol.status, "nfev", sol.nfev)
print("vterm_early", " ".join("%.3f" % v for v in vt[:6]))
print("vterm_late", " ".join("%.3f" % v for v in vt[-4:]))
print("q_coulomb", "%.0f" % q, "i0_ma", "%.0f" % (cur[1]*1000))
print("mno2_left", "%.5f" % yf[9], "zn_left", "%.5f" % yf[8])
'''


def sweep():
    for R in (3.9, 24.0, 62.0):
        gel = 1.0 / R
        put(f"{LIB}#V_160", {f"{M}/Node_18": gel})
        export()
        code = (RUNNER.replace("@DIR@", MODEL_DIR)
                      .replace("@MOD@", MODNAME)
                      .replace("@TEND@", repr(T_END))
                      .replace("@GEL@", repr(gel)))
        r = subprocess.run(
            ["uv", "run", "--no-project", "--with", "numpy", "--with",
             "scipy", "python", "-c", code],
            capture_output=True, text=True,
            cwd="/home/heinz/1_Gits/CAM14/ProMo14")
        print(f"=== R = {R} ohm (Gel {gel:.4f} S) ===")
        print(r.stdout.strip() or ("ERR " + r.stderr[-300:]))
        sys.stdout.flush()

    # restore the ~1 A lamp
    put(f"{LIB}#V_160", {f"{M}/Node_18": 0.7})
    export()
    print("lamp restored to 0.7 S")


if __name__ == "__main__":
    sweep()
