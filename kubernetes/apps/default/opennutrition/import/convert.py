"""Turn the fetched Livsmedelsverket JSON (see fetch.py) into a CSV for openNutrition's CSV importer.

Usage: python convert.py <rawdir> <out.csv>
One row per food, values per 100 g edible portion. Headers are openNutrition nutrient codes
(src/lib/nutrients/registry.ts); `name_sv` is the Swedish name, read by import-slv.ts only.
"""
import collections
import csv
import json
import os
import sys

RAW, OUT = sys.argv[1], sys.argv[2]

# EuroFIR code -> (openNutrition code, factor). The energy row is picked by unit below.
MAP = {
    "PROT": ("protein", 1), "CHO": ("carbohydrate", 1), "FAT": ("fat", 1), "FIBT": ("fibre", 1),
    "SUGAR": ("sugars", 1), "FASAT": ("saturated_fat", 1), "FAMS": ("monounsaturated_fat", 1),
    "FAPU": ("polyunsaturated_fat", 1),
    # the table gives EPA and DHA in g, openNutrition keeps them in mg
    "F20:5": ("omega3_epa", 1000), "F22:6": ("omega3_dha", 1000),
    "CHORL": ("cholesterol", 1), "NA": ("sodium", 1), "K": ("potassium", 1), "CA": ("calcium", 1),
    "MG": ("magnesium", 1), "P": ("phosphorus", 1), "FE": ("iron", 1), "ZN": ("zinc", 1),
    "SE": ("selenium", 1), "ID": ("iodine", 1), "VITA": ("vitamin_a", 1), "THIACLHCL": ("vitamin_b1", 1),
    "RIBF": ("vitamin_b2", 1), "NIA": ("vitamin_b3", 1), "VITB6": ("vitamin_b6", 1), "FOL": ("vitamin_b9", 1),
    "VITB12": ("vitamin_b12", 1), "VITC": ("vitamin_c", 1), "VITD": ("vitamin_d", 1), "VITE": ("vitamin_e", 1),
    "WATER": ("water", 1), "ALC": ("alcohol", 1),
}
COLS = ["energy"] + [v[0] for v in MAP.values()]
UNKNOWN = {"N", "X"}  # value types that carry no number worth keeping

en = {f["nummer"]: f for f in json.load(open(os.path.join(RAW, "list-2.json"), encoding="utf-8"))}
sv = {f["nummer"]: f for f in json.load(open(os.path.join(RAW, "list-1.json"), encoding="utf-8"))}

stats = collections.Counter()
with open(OUT, "w", encoding="utf-8", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["id", "name", "name_sv"] + COLS)
    for nummer in sorted(en):
        path = os.path.join(RAW, "n", f"{nummer}.json")
        if not os.path.exists(path):
            stats["no nutrient file"] += 1
            continue
        row = {}
        for n in json.load(open(path, encoding="utf-8")):
            code, unit = n["euroFIRkod"], n["enhet"]
            if code == "ENERC":
                if unit != "kcal":
                    continue
                target, factor = "energy", 1
            elif code in MAP:
                target, factor = MAP[code]
            else:
                continue
            if n.get("viktGram") != 100 or n.get("matrisenhetkod") not in ("W", None):
                stats[f"skipped basis {n.get('matrisenhetkod')}"] += 1
                continue
            if n.get("vardetypkod") in UNKNOWN or n.get("varde") is None:
                stats["unknown value"] += 1
                continue
            if target in row:
                stats[f"duplicate {target}"] += 1
                continue
            v = float(n["varde"]) * factor
            row[target] = "tr" if n.get("vardetypkod") == "TR" and v == 0 else f"{v:.4f}".rstrip("0").rstrip(".")
        name = " ".join((en[nummer].get("namn") or "").split())
        name_sv = " ".join((sv.get(nummer, {}).get("namn") or "").split())
        if not name or "energy" not in row:
            stats["no name or energy"] += 1
            continue
        w.writerow([nummer, name, name_sv] + [row.get(c, "") for c in COLS])
        stats["foods"] += 1
print(dict(stats))
