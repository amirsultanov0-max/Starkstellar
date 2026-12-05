from pathlib import Path
from PIL import Image
import numpy as np
import rasterio
import warnings

from rasterio.errors import NotGeoreferencedWarning

warnings.filterwarnings(
    "ignore",
    category=NotGeoreferencedWarning
)

ROOT = Path("ml/data/external/oscd/train_labels")
OUT = Path("ml/data/processed/oscd/labels")

OUT.mkdir(parents=True, exist_ok=True)

total_positive = 0
total_negative = 0

masks = sorted(ROOT.rglob("*-cm.tif"))

assert len(masks) == 14, "Missing training masks"

for path in masks:
    city = path.parent.parent.name

    with rasterio.open(path) as src:
        tif = src.read(1)

    png = np.array(
        Image.open(path.parent / "cm.png").convert("L")
    )

    assert tif.shape == png.shape, city
    assert set(np.unique(tif)) <= {1, 2}, city

    binary = (tif == 2).astype(np.uint8)
    reference = (png > 127).astype(np.uint8)

    agreement = np.mean(binary == reference)

    print(
        f"{city:15s} | "
        f"Agreement: {agreement:.6%}"
    )

    assert np.array_equal(binary, reference), (
        f"Label mismatch: {city}"
    )

    np.save(OUT / f"{city}.npy", binary)

    positive = int(binary.sum())
    negative = binary.size - positive

    total_positive += positive
    total_negative += negative

total = total_positive + total_negative

print("\nLABEL PREPARATION COMPLETE")
print("Verified masks:", len(masks))
print("Changed pixels:", total_positive)
print("Unchanged pixels:", total_negative)
print("Total pixels:", total)
print("Change percentage:", 100 * total_positive / total)
print("Output:", OUT)
