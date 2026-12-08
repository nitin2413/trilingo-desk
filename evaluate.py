from collections import defaultdict

from app.model import classify, fields, samples

counts = defaultdict(list)
for r in samples:
    p = classify(r["subject"], r["body"])
    for group in [r["split"], "all"]:
        counts[group, r["style"]].append([p[f] == r[f] for f in fields])
print("Split | Style | N | Language | Category | Urgency")
print("---|---|---:|---:|---:|---:")
for (split, style), rows in sorted(counts.items()):
    print(
        split,
        style,
        len(rows),
        *(f"{sum(c) / len(c):.1%}" for c in zip(*rows)),
        sep=" | ",
    )
