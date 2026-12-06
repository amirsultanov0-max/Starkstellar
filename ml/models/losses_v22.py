"""
Starkstellar V2.2
Weighted BCE and batch-level Dice loss.

Controlled experiment:
Change the loss aggregation method while
preserving the original architecture.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F


class ChangeDetectionLoss(nn.Module):

    def __init__(self, positive_weight=5.0):
        super().__init__()

        self.register_buffer(
            "positive_weight",
            torch.tensor([positive_weight])
        )

    def forward(self, logits, targets):

        targets = targets.float()

        bce = F.binary_cross_entropy_with_logits(
            logits,
            targets,
            pos_weight=self.positive_weight
        )

        probabilities = torch.sigmoid(logits)

        # Aggregate over the entire batch instead
        # of computing Dice independently per patch.

        intersection = (
            probabilities * targets
        ).sum()

        denominator = (
            probabilities.sum() + targets.sum()
        )

        dice_loss = 1 - (
            (2 * intersection + 1e-6)
            / (denominator + 1e-6)
        )

        return 0.5 * bce + 0.5 * dice_loss
