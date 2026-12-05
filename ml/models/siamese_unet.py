import torch
import torch.nn as nn
import torch.nn.functional as F


class ConvBlock(nn.Module):
    def __init__(self, in_channels, out_channels):
        super().__init__()

        self.layers = nn.Sequential(
            nn.Conv2d(
                in_channels, out_channels,
                kernel_size=3, padding=1,
                bias=False
            ),
            nn.GroupNorm(8, out_channels),
            nn.ReLU(inplace=True),

            nn.Conv2d(
                out_channels, out_channels,
                kernel_size=3, padding=1,
                bias=False
            ),
            nn.GroupNorm(8, out_channels),
            nn.ReLU(inplace=True)
        )

    def forward(self, x):
        return self.layers(x)


class SiameseUNet(nn.Module):
    def __init__(self, in_channels=6):
        super().__init__()

        self.enc1 = ConvBlock(in_channels, 16)
        self.enc2 = ConvBlock(16, 32)
        self.enc3 = ConvBlock(32, 64)
        self.enc4 = ConvBlock(64, 128)

        self.pool = nn.MaxPool2d(2)

        self.dec3 = ConvBlock(128 + 64, 64)
        self.dec2 = ConvBlock(64 + 32, 32)
        self.dec1 = ConvBlock(32 + 16, 16)

        self.output = nn.Conv2d(16, 1, 1)

    def encode(self, x):
        x1 = self.enc1(x)
        x2 = self.enc2(self.pool(x1))
        x3 = self.enc3(self.pool(x2))
        x4 = self.enc4(self.pool(x3))

        return x1, x2, x3, x4

    def upsample(self, x, skip):
        x = F.interpolate(
            x,
            size=skip.shape[-2:],
            mode="bilinear",
            align_corners=False
        )
        return torch.cat([x, skip], dim=1)

    def forward(self, before, after):
        if before.shape != after.shape:
            raise ValueError("Image shapes must match")

        features_before = self.encode(before)
        features_after = self.encode(after)

        d1, d2, d3, d4 = [
            torch.abs(b - a)
            for b, a in zip(
                features_before,
                features_after
            )
        ]

        x = self.dec3(self.upsample(d4, d3))
        x = self.dec2(self.upsample(x, d2))
        x = self.dec1(self.upsample(x, d1))

        return self.output(x)
