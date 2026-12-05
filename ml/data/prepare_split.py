from pathlib import Path
import json
import numpy as np

root = Path("ml/data/processed/oscd")
labels = root / "labels"

cities = sorted(p.stem for p in labels.glob("*.npy"))

assert len(cities) == 14

validation = ["beirut", "nantes", "pisa"]

assert set(validation).issubset(cities)

training = [
    city for city in cities
    if city not in validation
]

splits = {
    "train": training,
    "validation": validation
}

(root / "splits.json").write_text(
    json.dumps(splits, indent=2)
)

for split, locations in splits.items():
    positive = 0
    total = 0

    for city in locations:
        mask = np.load(labels / f"{city}.npy")
        positive += int(mask.sum())
        total += mask.size

    print(f"\n{split.upper()}")
    print("Locations:", len(locations))
    print("Cities:", ", ".join(locations))
    print("Total pixels:", total)
    print("Changed pixels:", positive)
    print("Change rate:", round(100 * positive / total, 4), "%")

print("\nSpatial split saved successfully.")
