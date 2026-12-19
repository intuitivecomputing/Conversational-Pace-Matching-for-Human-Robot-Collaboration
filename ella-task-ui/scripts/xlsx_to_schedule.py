#!/usr/bin/env python3
import json, os, sys, zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
XLSX = os.path.join(HERE, "..", "docs", "Human Study Schedule.xlsx")
OUT = os.path.join(HERE, "..", "schedule.json")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
TASK = {"desert": "task2", "arctic": "task3"}

def cells(z):
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    root = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    for row in root.findall(".//m:row", NS):
        d = {}
        for c in row.findall("m:c", NS):
            v = c.find("m:v", NS)
            if v is None:
                continue
            val = shared[int(v.text)] if c.get("t") == "s" else v.text
            col = "".join(ch for ch in c.get("r") if ch.isalpha())
            d[col] = val
        yield d

def main():
    z = zipfile.ZipFile(XLSX)
    out = {}
    for d in cells(z):
        pid = d.get("A")
        try:
            pid = str(int(float(pid)))
        except (TypeError, ValueError):
            continue
        t1, t2 = str(d.get("B", "")).strip().lower(), str(d.get("D", "")).strip().lower()
        if t1 not in TASK or t2 not in TASK:
            continue
        out[pid] = {
            "order": [TASK[t1], TASK[t2]],
            "models": [str(d.get("C", "")).strip(), str(d.get("E", "")).strip()],
            "sequence": str(d.get("F", "")).strip(),
        }
    json.dump(out, open(OUT, "w"), indent=1)
    print(f"wrote {OUT}: {len(out)} participants")

if __name__ == "__main__":
    main()
