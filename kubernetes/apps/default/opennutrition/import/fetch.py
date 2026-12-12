"""Fetch Livsmedelsverket's food database (open API, CC BY 4.0) into ./raw as JSON.

Usage: python fetch.py <outdir>
Re-runnable: files already on disk are kept.
"""
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://dataportal.livsmedelsverket.se/livsmedel/api/v1"
OUT = sys.argv[1]
os.makedirs(os.path.join(OUT, "n"), exist_ok=True)


def get(url):
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "food-table-import", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if attempt == 4:
                raise
            time.sleep(2 * (attempt + 1))


def food_list(lang):
    path = os.path.join(OUT, f"list-{lang}.json")
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    foods, offset = [], 0
    while True:
        d = get(f"{BASE}/livsmedel?offset={offset}&limit=500&sprak={lang}")
        foods += d["livsmedel"]
        offset += len(d["livsmedel"])
        if offset >= d["_meta"]["totalRecords"] or not d["livsmedel"]:
            break
    json.dump(foods, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return foods


def nutrients(nummer):
    path = os.path.join(OUT, "n", f"{nummer}.json")
    if os.path.exists(path):
        return
    d = get(f"{BASE}/livsmedel/{nummer}/naringsvarden?sprak=2")
    json.dump(d, open(path + ".tmp", "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(path + ".tmp", path)
    time.sleep(0.1)


en = food_list(2)
sv = food_list(1)
print("foods:", len(en), len(sv), flush=True)
with ThreadPoolExecutor(4) as ex:
    for i, _ in enumerate(ex.map(nutrients, [f["nummer"] for f in en])):
        if i % 250 == 0:
            print(i, flush=True)
print("done", len(os.listdir(os.path.join(OUT, "n"))))
