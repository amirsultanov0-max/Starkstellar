"""
STARKSTELLAR V2.3
Supervised multispectral satellite change detection.

Randomly initialised Siamese U-Net.
Real OSCD imagery and reference annotations.
Geographically separated development splits.
Full-scene validation without duplicate pixels.
"""

from pathlib import Path
from datetime import datetime, timezone

import csv
import json
import random
import time
import subprocess
import hashlib
import platform
import argparse

import numpy as np
import torch

from torch.utils.data import DataLoader

from data.oscd_dataset import OSCDDataset
from models.siamese_unet_v23 import SiameseUNetV23
from models.losses import ChangeDetectionLoss
from models.metrics import calculate_metrics


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "ml/data/processed/oscd"

CONFIG = ROOT / "ml/experiments/v23_config.json"

EVIDENCE = ROOT / "research_evidence/experiments"
CHECKPOINTS = ROOT / "ml/checkpoints"


def sha256(file):

    return hashlib.sha256(
        file.read_bytes()
    ).hexdigest()


def git_info():

    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True
        ).strip()

        status = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            text=True
        ).strip()

        return {
            "commit": commit,
            "working_tree_dirty": bool(status),
            "working_tree_status": status
        }

    except Exception:
        return {"commit": "unavailable"}


def set_seed(seed):

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)

    if torch.backends.mps.is_available():
        torch.mps.manual_seed(seed)


def verify_data():

    splits = json.loads(
        (DATA / "splits.json").read_text()
    )

    assert not (
        set(splits["train"])
        & set(splits["validation"])
    )

    total_pixels = 0

    for split in ["train", "validation"]:

        for city in splits[split]:

            folder = DATA / "images" / city

            a = np.load(
                folder / "before.npy",
                mmap_mode="r"
            )

            b = np.load(
                folder / "after.npy",
                mmap_mode="r"
            )

            valid = np.load(
                folder / "valid.npy",
                mmap_mode="r"
            )

            labels = np.load(
                DATA / "labels" / f"{city}.npy",
                mmap_mode="r"
            )

            assert a.shape == b.shape
            assert a.shape[0] == 6
            assert a.shape[1:] == labels.shape
            assert valid.shape == labels.shape

            assert np.isfinite(a).all()
            assert np.isfinite(b).all()
            assert np.isin(labels, [0, 1]).all()

            # Existing loss assumes valid pixels.
            # Abort rather than learn invalid labels.

            if not valid.all():
                raise ValueError(
                    f"Invalid pixels in {city}. "
                    "Masked loss required."
                )

            total_pixels += labels.size

    print("Dataset verification: PASS")
    print(f"Valid pixels: {total_pixels:,}")

    return splits


def positions(length, patch_size, stride):

    starts = list(range(
        0,
        length - patch_size + 1,
        stride
    ))

    last = length - patch_size

    if starts[-1] != last:
        starts.append(last)

    return starts


@torch.no_grad()
def validate(model, loss_fn, dataset, device,
             batch_size, stride):

    model.eval()

    counts = {
        "tp": 0, "fp": 0,
        "fn": 0, "tn": 0
    }

    patch_loss = 0.0
    patch_count = 0

    city_results = {}
    p = dataset.patch_size

    for city, scene in dataset.scenes.items():

        before, after, labels = scene
        h, w = labels.shape

        probability_sum = np.zeros(
            (h, w), dtype=np.float32
        )

        coverage = np.zeros(
            (h, w), dtype=np.uint16
        )

        coords = [
            (y, x)
            for y in positions(h, p, stride)
            for x in positions(w, p, stride)
        ]

        for start in range(
            0, len(coords), batch_size
        ):

            batch = coords[
                start:start + batch_size
            ]

            a = torch.from_numpy(np.stack([
                before[:, y:y+p, x:x+p]
                for y, x in batch
            ])).float().to(device)

            b = torch.from_numpy(np.stack([
                after[:, y:y+p, x:x+p]
                for y, x in batch
            ])).float().to(device)

            target = torch.from_numpy(np.stack([
                labels[y:y+p, x:x+p]
                for y, x in batch
            ])).float().unsqueeze(1).to(device)

            logits = model(a, b)

            loss = loss_fn(logits, target)

            patch_loss += loss.item() * len(batch)
            patch_count += len(batch)

            probabilities = (
                torch.sigmoid(logits)
                .cpu().numpy()[:, 0]
            )

            for (y, x), probability in zip(
                batch, probabilities
            ):

                probability_sum[
                    y:y+p, x:x+p
                ] += probability

                coverage[
                    y:y+p, x:x+p
                ] += 1

        assert np.all(coverage > 0)

        probabilities = probability_sum / coverage

        prediction = probabilities >= 0.5
        truth = labels == 1

        city_counts = {
            "tp": int((prediction & truth).sum()),
            "fp": int((prediction & ~truth).sum()),
            "fn": int((~prediction & truth).sum()),
            "tn": int((~prediction & ~truth).sum())
        }

        assert sum(city_counts.values()) == labels.size

        for key in counts:
            counts[key] += city_counts[key]

        city_results[city] = {
            **calculate_metrics(city_counts),
            **city_counts
        }

        print(
            f"  Validation {city:12s} "
            f"F1={city_results[city]['f1']:.4f}",
            flush=True
        )

    metrics = calculate_metrics(counts)

    return (
        patch_loss / patch_count,
        metrics,
        counts,
        city_results
    )


def save_checkpoint(file, payload):

    temporary = file.with_suffix(".tmp")

    torch.save(payload, temporary)
    temporary.replace(file)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--smoke-test",
        action="store_true"
    )

    args = parser.parse_args()

    config = json.loads(CONFIG.read_text())

    set_seed(config["seed"])

    if not torch.backends.mps.is_available():
        raise RuntimeError(
            "Apple MPS acceleration unavailable"
        )

    device = torch.device("mps")

    stamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    mode = (
        "smoke" if args.smoke_test
        else "training"
    )

    run_id = f"v23_{mode}_{stamp}"

    run = EVIDENCE / run_id
    run.mkdir(parents=True, exist_ok=False)

    checkpoint_dir = CHECKPOINTS / run_id
    checkpoint_dir.mkdir(
        parents=True, exist_ok=False
    )

    print("=" * 70)
    print("STARKSTELLAR V2.3")
    print("SUPERVISED SATELLITE CHANGE DETECTION")
    print("=" * 70)
    print("Run:", run_id)
    print("Device:", device)
    print("PyTorch:", torch.__version__)
    print("Pretrained weights: NONE")
    print("Mode:", mode)

    splits = verify_data()

    train = OSCDDataset(
        root=DATA,
        split="train",
        patch_size=config["patch_size"],
        stride=config["train_stride"]
    )

    validation = OSCDDataset(
        root=DATA,
        split="validation",
        patch_size=config["patch_size"],
        stride=config["validation_stride"]
    )

    loader = DataLoader(
        train,
        batch_size=config["batch_size"],
        shuffle=True,
        num_workers=0,
        pin_memory=False
    )

    model = SiameseUNetV23().to(device)

    parameters = sum(
        p.numel()
        for p in model.parameters()
        if p.requires_grad
    )

    assert parameters == config["trainable_parameters"]

    loss_fn = ChangeDetectionLoss(
        positive_weight=config["positive_weight"]
    ).to(device)

    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=config["learning_rate"],
        weight_decay=config["weight_decay"]
    )

    epochs = (
        1 if args.smoke_test
        else config["max_epochs"]
    )

    metadata = {
        "run_id": run_id,
        "started_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "mode": mode,
        "configuration": config,
        "effective_epochs": epochs,
        "effective_batch_limit": (
            4 if args.smoke_test else None
        ),
        "parameters": parameters,
        "initialization": "random",
        "device": str(device),
        "hardware": platform.platform(),
        "torch_version": torch.__version__,
        "git": git_info(),
        "splits": splits,
        "training_patches": len(train),
        "validation_patches": len(validation),
        "validation_threshold": 0.5,
        "validation_merge": "mean_probability",
        "official_test_used": False,
        "source_hashes": {
            str(file.relative_to(ROOT)):
            sha256(file)
            for file in [
                Path(__file__).resolve(),
                CONFIG,
                ROOT / "ml/data/oscd_dataset.py",
                ROOT / "ml/models/siamese_unet.py",
                ROOT / "ml/models/siamese_unet_v23.py",
                ROOT / "ml/models/losses.py",
                ROOT / "ml/models/metrics.py",
                EVIDENCE / "v2_preprocessing_report.json"
            ]
        }
    }

    (run / "configuration.json").write_text(
        json.dumps(metadata, indent=2)
    )

    print("Trainable parameters:", f"{parameters:,}")
    print("Training patches:", len(train))
    print("Validation patches:", len(validation))
    print("Batches per full epoch:", len(loader))
    print("Maximum epochs:", epochs)
    print("Experiment record:", run)

    fields = [
        "epoch", "training_loss",
        "validation_patch_loss",
        "precision", "recall", "f1", "iou",
        "accuracy", "tp", "fp", "fn", "tn",
        "learning_rate", "seconds"
    ]

    metrics_file = run / "training_metrics.csv"

    best_f1 = -1.0
    best_epoch = None
    stale = 0

    started = time.perf_counter()

    for epoch in range(1, epochs + 1):

        epoch_started = time.perf_counter()

        model.train()

        total_loss = 0.0
        samples = 0

        print(
            f"\nEPOCH {epoch:02d}/{epochs:02d}",
            flush=True
        )

        for step, (a, b, target) in enumerate(
            loader, start=1
        ):

            a = a.to(device)
            b = b.to(device)
            target = target.to(device)

            optimizer.zero_grad(set_to_none=True)

            logits = model(a, b)

            loss = loss_fn(logits, target)

            if not torch.isfinite(loss).item():
                raise RuntimeError(
                    "Non-finite training loss"
                )

            loss.backward()

            optimizer.step()

            value = loss.item()

            total_loss += value * a.shape[0]
            samples += a.shape[0]

            if step == 1 or step % 20 == 0:

                print(
                    f"  Batch {step:03d}/{len(loader):03d}"
                    f" | Loss {value:.5f}"
                    f" | Mean {total_loss/samples:.5f}",
                    flush=True
                )

            if args.smoke_test and step >= 4:
                break

        training_loss = total_loss / samples

        print("  Full-scene validation...")

        validation_loss, metrics, counts, cities = (
            validate(
                model,
                loss_fn,
                validation,
                device,
                config["batch_size"],
                config["validation_stride"]
            )
        )

        elapsed = time.perf_counter() - epoch_started

        row = {
            "epoch": epoch,
            "training_loss": training_loss,
            "validation_patch_loss": validation_loss,
            **metrics,
            **counts,
            "learning_rate": optimizer.param_groups[0]["lr"],
            "seconds": elapsed
        }

        with metrics_file.open(
            "a", newline=""
        ) as file:

            writer = csv.DictWriter(
                file, fieldnames=fields
            )

            if file.tell() == 0:
                writer.writeheader()

            writer.writerow(row)

        (run / f"epoch_{epoch:02d}_cities.json").write_text(
            json.dumps(cities, indent=2)
        )

        print("-" * 70)
        print(f"Training loss:   {training_loss:.6f}")
        print(f"Validation loss: {validation_loss:.6f}")
        print(f"Precision:       {metrics['precision']:.2%}")
        print(f"Recall:          {metrics['recall']:.2%}")
        print(f"F1:              {metrics['f1']:.2%}")
        print(f"IoU:             {metrics['iou']:.2%}")
        print(f"Epoch duration:  {elapsed:.1f}s")

        improved = metrics["f1"] > best_f1

        if improved:
            best_f1 = metrics["f1"]
            best_epoch = epoch
            stale = 0
        else:
            stale += 1

        payload = {
            "model_state_dict": model.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(),
            "epoch": epoch,
            "configuration": config,
            "metrics": metrics,
            "counts": counts,
            "run_id": run_id,
            "mode": mode,
            "best_f1": best_f1,
            "best_epoch": best_epoch
        }

        save_checkpoint(
            checkpoint_dir / "last.pt",
            payload
        )

        if improved:

            save_checkpoint(
                checkpoint_dir / "best.pt",
                payload
            )

            print("  New best checkpoint saved.")
        else:
            print(
                "  Epochs without improvement:",
                stale
            )

        if stale >= config["early_stopping_patience"]:
            print("Early stopping triggered.")
            break

    summary = {
        "run_id": run_id,
        "mode": mode,
        "completed_epochs": epoch,
        "best_epoch": best_epoch,
        "best_validation_f1": best_f1,
        "duration_seconds": (
            time.perf_counter() - started
        ),
        "checkpoint": str(
            checkpoint_dir / "best.pt"
        ),
        "official_test_used": False
    }

    (run / "summary.json").write_text(
        json.dumps(summary, indent=2)
    )

    print("\n" + "=" * 70)
    print("SMOKE TEST COMPLETE" if args.smoke_test
          else "TRAINING COMPLETE")
    print("Best epoch:", best_epoch)
    print(f"Best validation F1: {best_f1:.2%}")
    print("Evidence:", run)
    print("Checkpoint:", checkpoint_dir / "best.pt")
    print("=" * 70)


if __name__ == "__main__":
    main()
