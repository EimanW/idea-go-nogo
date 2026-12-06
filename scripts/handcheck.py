"""Interactive hand-check for eval/finetune_handcheck.csv. Saves after every row."""
import csv, json, sys

PATH = "eval/finetune_handcheck.csv"
ANCHOR5 = {
    "demand_pain": "5 = many independent sources show the same strong, recurring problem",
    "competition": "5 = few or weak direct competitors, room to enter",
    "differentiation": "5 = a clear gap existing products don't address",
    "feasibility": "5 = fits the student's hours, skills and compute with margin",
    "risk": "5 = no legal, privacy, safety or platform-dependency concern",
    "learning": "5 = teaches skills the student wants, shows well on a CV",
}
who = input("Your name (Eiman/Sulaim): ").strip() or "Eiman"
limit = int(input("How many rows this session (e.g. 30): ") or "30")

with open(PATH, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
fields = list(rows[0].keys())
if "checked_by" not in fields:
    fields.append("checked_by")

def save():
    with open(PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

done = 0
for i, r in enumerate(rows, 1):
    if r.get("checked", "").lower() == "true":
        continue
    if done >= limit:
        break
    print("\n" + "=" * 70)
    print(f"[{i}/{len(rows)}]  {r['idea']}   |   DIMENSION: {r['dimension'].upper()}")
    print(f"Rubric: {ANCHOR5.get(r['dimension'], '')}  (0 = worst for the student)")
    print("Evidence:")
    try:
        for e in json.loads(r["evidence"]):
            print(f"  [{e['evidence_id']}] ({e['source']}) {e['quote']}")
    except Exception:
        print("  " + r["evidence"][:400])
    print(f"DRAFT: {r['draft_score']}  -  {r['draft_reason']}")
    a = input("Enter = agree | number 0-5 = your score | a = abstain | s = skip | q = quit: ").strip().lower()
    if a == "q":
        break
    if a == "s":
        continue
    if a == "":
        r["human_score"], r["human_reason"] = r["draft_score"], r["draft_reason"]
    elif a == "a":
        r["human_score"] = "null"
        r["human_reason"] = input("Why abstain (no supporting evidence)?: ").strip() or "no supporting evidence, abstain"
    else:
        try:
            v = float(a)
            assert 0 <= v <= 5 and (v * 2).is_integer()
        except Exception:
            print("Use 0-5 in 0.5 steps. Skipping this row.")
            continue
        r["human_score"] = str(v)
        r["human_reason"] = input("Short reason: ").strip()
    r["checked"] = "true"
    r["checked_by"] = who
    save()
    done += 1

total = sum(1 for r in rows if r.get("checked", "").lower() == "true")
print(f"\nSaved. You checked {done} this session. Total checked: {total}/{len(rows)}")
