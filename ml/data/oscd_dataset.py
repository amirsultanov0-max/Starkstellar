from pathlib import Path
import json
import numpy as np
import torch
from torch.utils.data import Dataset


class OSCDDataset(Dataset):

    def __init__(
        self,
        root="ml/data/processed/oscd",
        split="train",
        patch_size=64,
        stride=64
    ):
        self.root = Path(root)
        self.split = split
        self.patch_size = patch_size
        self.samples = []
        self.scenes = {}

        splits = json.loads(
            (self.root / "splits.json").read_text()
        )

        for city in splits[split]:

            before = np.load(
                self.root / "images" / city / "before.npy",
                mmap_mode="r"
            )

            after = np.load(
                self.root / "images" / city / "after.npy",
                mmap_mode="r"
            )

            mask = np.load(
                self.root / "labels" / f"{city}.npy",
                mmap_mode="r"
            )

            assert before.shape == after.shape
            assert before.shape[0] == 6
            assert before.shape[1:] == mask.shape

            self.scenes[city] = (before, after, mask)

            height, width = mask.shape

            def positions(length):
                if length < patch_size:
                    raise ValueError("Scene smaller than patch size")

                starts = list(range(
                    0, length-patch_size+1, stride
                ))

                last = length - patch_size

                if starts[-1] != last:
                    starts.append(last)

                return starts

            for y in positions(height):
                for x in positions(width):

                    self.samples.append((city, y, x))

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, index):

        city, y, x = self.samples[index]
        p = self.patch_size

        before, after, mask = self.scenes[city]

        a = before[:, y:y+p, x:x+p].copy()
        b = after[:, y:y+p, x:x+p].copy()
        m = mask[y:y+p, x:x+p].copy()

        a = torch.from_numpy(a).float()
        b = torch.from_numpy(b).float()
        m = torch.from_numpy(m).float().unsqueeze(0)

        if self.split == "train":

            if torch.rand(1).item() < 0.5:
                a = torch.flip(a, [-1])
                b = torch.flip(b, [-1])
                m = torch.flip(m, [-1])

            if torch.rand(1).item() < 0.5:
                a = torch.flip(a, [-2])
                b = torch.flip(b, [-2])
                m = torch.flip(m, [-2])

            k = int(torch.randint(0, 4, (1,)).item())

            a = torch.rot90(a, k, [-2, -1])
            b = torch.rot90(b, k, [-2, -1])
            m = torch.rot90(m, k, [-2, -1])

        return a.contiguous(), b.contiguous(), m.contiguous()
