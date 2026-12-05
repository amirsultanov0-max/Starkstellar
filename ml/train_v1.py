from pathlib import Path
import csv
import random

import numpy as np
import rasterio
import geopandas as gpd
import torch
import torch.nn as nn

from torch.utils.data import Dataset, DataLoader

# =========================
# 1. Configuration
# =========================

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "uzspace_ch2_new_tashkent_pack"
DATA = PACK / "02_sentinel2"

SEED = 42
PATCH_SIZE = 64
BATCH_SIZE = 16
EPOCHS = 10
LEARNING_RATE = 0.001

TRAIN_SAMPLES = 2048
VAL_SAMPLES = 512

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

device = torch.device(
    "mps" if torch.backends.mps.is_available()
    else "cpu"
)

print("Training device:", device)

CHECKPOINTS = ROOT / "ml/checkpoints"
EXPERIMENTS = ROOT / "ml/experiments"

CHECKPOINTS.mkdir(exist_ok=True)
EXPERIMENTS.mkdir(exist_ok=True)

# =========================
# 2. Load satellite imagery
# =========================

def read_image(path):
    with rasterio.open(path) as src:
        image = src.read().astype(np.float32)
        return np.clip(image / 10000.0, 0, 1)


before = read_image(
    DATA / "s2_20230817_10m_6band.tif"
)

after = read_image(
    DATA / "s2_20250816_10m_6band.tif"
)

valid = np.load(
    ROOT / "ml/data/valid_mask.npy"
)

blocks = gpd.read_file(
    ROOT / "ml/annotations/spatial_splits.gpkg"
)

assert before.shape == after.shape
assert before.shape[0] == 6
assert valid.shape == before.shape[1:]

print("Before image:", before.shape)
print("After image:", after.shape)

# =========================
# 3. Self-supervised dataset
# =========================

class SatelliteDataset(Dataset):

    def __init__(self, split, count, seed):

        self.count = count
        self.seed = seed
        self.regions = blocks[
            blocks["split"] == split
        ].to_dict("records")

        assert len(self.regions) > 0

    def __len__(self):
        return self.count

    def sample_patch(self, rng, image):

        for _ in range(100):

            block = self.regions[
                rng.integers(len(self.regions))
            ]

            r = rng.integers(
                block["row_start"],
                block["row_end"] - PATCH_SIZE + 1
            )

            c = rng.integers(
                block["col_start"],
                block["col_end"] - PATCH_SIZE + 1
            )

            mask = valid[
                r:r + PATCH_SIZE,
                c:c + PATCH_SIZE
            ]

            if mask.all():

                return image[
                    :,
                    r:r + PATCH_SIZE,
                    c:c + PATCH_SIZE
                ].copy()

        raise RuntimeError(
            "Could not extract a valid patch"
        )

    def __getitem__(self, index):

        rng = np.random.default_rng(
            self.seed + index
        )

        image = before if rng.random() < 0.5 else after

        a = self.sample_patch(rng, image)
        b = a.copy()

        label = float(index % 2)

        if label == 1:

            donor = self.sample_patch(rng, image)

            size = int(rng.integers(8, 33))

            y = int(rng.integers(
                0, PATCH_SIZE - size + 1
            ))

            x = int(rng.integers(
                0, PATCH_SIZE - size + 1
            ))

            b[:, y:y + size, x:x + size] = (
                donor[:, y:y + size, x:x + size]
            )

        # Apply small radiometric variations
        # to both positive and negative examples.

        gain = rng.uniform(0.97, 1.03)

        noise = rng.normal(
            0, 0.003, size=b.shape
        ).astype(np.float32)

        b = np.clip(
            b * gain + noise, 0, 1
        ).astype(np.float32)

        return (
            torch.from_numpy(a),
            torch.from_numpy(b),
            torch.tensor(label, dtype=torch.float32)
        )


train_data = SatelliteDataset(
    "train", TRAIN_SAMPLES, SEED
)

val_data = SatelliteDataset(
    "val", VAL_SAMPLES, SEED + 100000
)

train_loader = DataLoader(
    train_data,
    batch_size=BATCH_SIZE,
    shuffle=True,
    num_workers=0
)

val_loader = DataLoader(
    val_data,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)

print("Training examples:", len(train_data))
print("Validation examples:", len(val_data))

# =========================
# 4. Our Siamese CNN
# =========================

class StarkstellarV1(nn.Module):

    def __init__(self):
        super().__init__()

        self.encoder = nn.Sequential(

            nn.Conv2d(6, 16, 3, padding=1),
            nn.BatchNorm2d(16),
            nn.ReLU(),
            nn.MaxPool2d(2),

            nn.Conv2d(16, 32, 3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(),
            nn.MaxPool2d(2),

            nn.Conv2d(32, 64, 3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(),
            nn.MaxPool2d(2),
        )

        self.classifier = nn.Sequential(

            nn.AdaptiveMaxPool2d(1),
            nn.Flatten(),

            nn.Linear(64, 32),
            nn.ReLU(),

            nn.Dropout(0.1),

            nn.Linear(32, 1)
        )

    def forward(self, a, b):

        fa = self.encoder(a)
        fb = self.encoder(b)

        difference = torch.abs(fa - fb)

        return self.classifier(
            difference
        ).squeeze(1)


model = StarkstellarV1().to(device)

parameters = sum(
    p.numel()
    for p in model.parameters()
    if p.requires_grad
)

print("\nSTARKSTELLAR V1")
print(model)
print("Trainable parameters:", parameters)

# =========================
# 5. Training configuration
# =========================

criterion = nn.BCEWithLogitsLoss()

optimizer = torch.optim.AdamW(
    model.parameters(),
    lr=LEARNING_RATE,
    weight_decay=1e-4
)

# =========================
# 6. Training and validation
# =========================

def run_epoch(loader, training):

    model.train(training)

    total_loss = 0.0
    correct = 0
    total = 0

    with torch.set_grad_enabled(training):

        for a, b, labels in loader:

            a = a.to(device)
            b = b.to(device)
            labels = labels.to(device)

            if training:
                optimizer.zero_grad()

            logits = model(a, b)
            loss = criterion(logits, labels)

            if training:
                loss.backward()
                optimizer.step()

            predictions = (
                logits >= 0
            ).float()

            total_loss += (
                loss.item() * labels.size(0)
            )

            correct += (
                predictions == labels
            ).sum().item()

            total += labels.size(0)

    return total_loss / total, correct / total


best_loss = float("inf")

log_path = EXPERIMENTS / "v1_training.csv"

print("\nTRAINING STARTED\n", flush=True)

with log_path.open("w", newline="") as file:

    writer = csv.writer(file)

    writer.writerow([
        "epoch",
        "train_loss",
        "train_accuracy",
        "val_loss",
        "val_accuracy"
    ])

    for epoch in range(1, EPOCHS + 1):

        train_loss, train_acc = run_epoch(
            train_loader, True
        )

        val_loss, val_acc = run_epoch(
            val_loader, False
        )

        writer.writerow([
            epoch,
            train_loss,
            train_acc,
            val_loss,
            val_acc
        ])

        file.flush()

        print(
            f"Epoch {epoch:02d}/{EPOCHS} | "
            f"Train loss: {train_loss:.4f} | "
            f"Train acc: {train_acc:.2%} | "
            f"Val loss: {val_loss:.4f} | "
            f"Val acc: {val_acc:.2%}",
            flush=True
        )

        if val_loss < best_loss:

            best_loss = val_loss

            torch.save({
                "model_state_dict": model.state_dict(),
                "epoch": epoch,
                "val_loss": val_loss,
                "val_accuracy": val_acc,
                "parameters": parameters,
                "patch_size": PATCH_SIZE,
                "seed": SEED,
                "task": "synthetic_change_detection"
            }, CHECKPOINTS / "starkstellar_v1_best.pt")

            print("Best checkpoint saved", flush=True)

print("\nTRAINING COMPLETE")
print("Best validation loss:", best_loss)
print("Training log:", log_path)
print("Checkpoint:", CHECKPOINTS / "starkstellar_v1_best.pt")

