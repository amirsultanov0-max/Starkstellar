"""
Starkstellar V2.3
Siamese U-Net with learnable temporal fusion.

Preserves before, after and absolute difference
features at every encoder scale.

Random initialization. No pretrained weights.
"""

import torch
import torch.nn as nn

from models.siamese_unet import SiameseUNet


class TemporalFusion(nn.Module):

    def __init__(self, channels):

        super().__init__()

        self.fusion = nn.Sequential(

            nn.Conv2d(
                channels * 3,
                channels,
                kernel_size=1,
                bias=False
            ),

            nn.GroupNorm(8, channels),

            nn.ReLU(inplace=True)
        )

    def forward(self, before, after):

        difference = torch.abs(after - before)

        combined = torch.cat(
            [before, after, difference],
            dim=1
        )

        return self.fusion(combined)


class SiameseUNetV23(SiameseUNet):

    def __init__(self, in_channels=6):

        super().__init__(
            in_channels=in_channels
        )

        self.fusion1 = TemporalFusion(16)
        self.fusion2 = TemporalFusion(32)
        self.fusion3 = TemporalFusion(64)
        self.fusion4 = TemporalFusion(128)

    def forward(self, before, after):

        if before.shape != after.shape:
            raise ValueError(
                "Image shapes must match"
            )

        a1, a2, a3, a4 = self.encode(before)
        b1, b2, b3, b4 = self.encode(after)

        d1 = self.fusion1(a1, b1)
        d2 = self.fusion2(a2, b2)
        d3 = self.fusion3(a3, b3)
        d4 = self.fusion4(a4, b4)

        x = self.dec3(
            self.upsample(d4, d3)
        )

        x = self.dec2(
            self.upsample(x, d2)
        )

        x = self.dec1(
            self.upsample(x, d1)
        )

        return self.output(x)
