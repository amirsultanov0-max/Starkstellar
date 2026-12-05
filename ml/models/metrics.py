import torch


@torch.no_grad()
def confusion_counts(logits, targets, threshold=0.5):
    predictions = torch.sigmoid(logits) >= threshold
    targets = targets > 0.5

    return {
        "tp": int((predictions & targets).sum().item()),
        "fp": int((predictions & ~targets).sum().item()),
        "fn": int((~predictions & targets).sum().item()),
        "tn": int((~predictions & ~targets).sum().item()),
    }


def calculate_metrics(counts):
    tp = counts["tp"]
    fp = counts["fp"]
    fn = counts["fn"]
    tn = counts["tn"]

    def divide(a, b):
        return a / b if b else 0.0

    return {
        "accuracy": divide(tp + tn, tp + tn + fp + fn),
        "precision": divide(tp, tp + fp),
        "recall": divide(tp, tp + fn),
        "f1": divide(2 * tp, 2 * tp + fp + fn),
        "iou": divide(tp, tp + fp + fn),
    }
