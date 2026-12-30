import argparse
import json
import urllib.error
import urllib.parse
import urllib.request


LIBRARY = "https://w3id.org/promo/library"
INVENTORY = "https://w3id.org/promo/ontology#V_6"
SLOT = f"{LIBRARY}#E_51"
OLD_RHS = "Integral( reactions!dndt :: universe!t in [ universe!to, universe!te ] )"
NEW_RHS = "Integral( reactions!dndt :: universe!t in [ universe!to, universe!t ] )"


def request(base, method, path, payload=None):
    req = urllib.request.Request(
        base.rstrip("/") + path, method=method,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"{method} {path}: {error.code} {error.read().decode()}") from error


def migrate(base, apply=False):
    query = urllib.parse.urlencode({"graph": LIBRARY})
    context = request(base, "GET", f"/api/equation/context?{query}")
    inventory = next(v for v in context["variables"] if v["iri"] == INVENTORY)
    equation = next(e for e in inventory["equations"].values() if e["iri"] == SLOT)
    if equation["rhs"] not in (OLD_RHS, NEW_RHS):
        raise RuntimeError(f"Unexpected {SLOT} form; refusing replacement: {equation['rhs']}")
    catalogue = request(base, "GET", "/api/catalogue")["lines"]
    models = [line["iri"] for line in catalogue if line["type"] == "model"]
    assignments = []
    for line in catalogue:
        if line["type"] == "assignment":
            aq = urllib.parse.urlencode({"graph": line["iri"]})
            assignments.extend(request(base, "GET", f"/api/behaviour/assignments?{aq}"))
    print(json.dumps({"models": models, "assignments": [
        {"entity_type": a["entity_type"], "states": a["state_variables"]}
        for a in assignments]}, indent=2))
    if equation["rhs"] == NEW_RHS:
        print(f"{SLOT}: already a running inventory slot")
        return False
    if not apply:
        print(f"Would replace {SLOT}: {OLD_RHS} -> {NEW_RHS}")
        return False
    payload = {
        "variable": INVENTORY, "internal_id": equation["internal_id"],
        "rhs": NEW_RHS, "network": equation["network"],
        "doc": equation.get("doc") or "",
        "equation_class": equation.get("equation_class"),
    }
    result = request(base, "POST", f"/api/equation/alternatives?{query}", payload)
    if result["iri"] != SLOT or result["internal_id"] != equation["internal_id"]:
        raise RuntimeError(f"Replacement changed equation identity: {result}")
    context = request(base, "GET", f"/api/equation/context?{query}")
    inventory = next(v for v in context["variables"] if v["iri"] == INVENTORY)
    updated = next(e for e in inventory["equations"].values() if e["iri"] == SLOT)
    if updated["rhs"] != NEW_RHS:
        raise RuntimeError(f"Read-back verification failed: {updated}")
    request(base, "POST", "/api/ontology/save", {})
    print(f"Migrated and saved {SLOT}; equation identity preserved")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Repair the surviving species running-integral slot through the API; audit model/assignment scope.")
    parser.add_argument("--base", default="http://localhost:8000")
    parser.add_argument("--apply", action="store_true",
                        help="Apply and save; without this flag, audit only")
    args = parser.parse_args()
    migrate(args.base, args.apply)
