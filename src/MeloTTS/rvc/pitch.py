"""Pitch of a voice, 100 values per second at 16 kHz, 0 where nothing is sung or voiced (RMVPE)."""
import librosa
import torch
from torch import nn
from torch.nn import functional as F

BLOCKS = 4   # residual blocks of each level
LEVELS = 5   # levels of the U-Net


class Residual(nn.Module):
    def __init__(self, inputs, outputs):
        super().__init__()
        self.conv = nn.Sequential(nn.Conv2d(inputs, outputs, 3, padding=1, bias=False), nn.BatchNorm2d(outputs), nn.ReLU(),
                                  nn.Conv2d(outputs, outputs, 3, padding=1, bias=False), nn.BatchNorm2d(outputs), nn.ReLU())
        self.shortcut = nn.Conv2d(inputs, outputs, 1) if inputs != outputs else nn.Identity()

    def forward(self, x):
        return self.conv(x) + self.shortcut(x)


class Level(nn.Module):
    def __init__(self, inputs, outputs):
        super().__init__()
        self.conv = nn.ModuleList(Residual(inputs if i == 0 else outputs, outputs) for i in range(BLOCKS))

    def forward(self, x):
        for block in self.conv:
            x = block(x)
        return x


class Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.bn = nn.BatchNorm2d(1)
        self.layers = nn.ModuleList(Level(1 if i == 0 else 8 * 2 ** i, 16 * 2 ** i) for i in range(LEVELS))

    def forward(self, x):
        x, kept = self.bn(x), []
        for level in self.layers:
            kept.append(level(x))
            x = F.avg_pool2d(kept[-1], 2)
        return x, kept


class Middle(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers = nn.ModuleList(Level(256 if i == 0 else 512, 512) for i in range(4))

    def forward(self, x):
        for level in self.layers:
            x = level(x)
        return x


class UpLevel(nn.Module):
    def __init__(self, inputs):
        super().__init__()
        outputs = inputs // 2
        self.conv1 = nn.Sequential(nn.ConvTranspose2d(inputs, outputs, 3, 2, padding=1, output_padding=1, bias=False),
                                   nn.BatchNorm2d(outputs), nn.ReLU())
        self.conv2 = nn.ModuleList(Residual(outputs * 2 if i == 0 else outputs, outputs) for i in range(BLOCKS))

    def forward(self, x, kept):
        x = torch.cat((self.conv1(x), kept), 1)
        for block in self.conv2:
            x = block(x)
        return x


class Decoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.layers = nn.ModuleList(UpLevel(512 // 2 ** i) for i in range(LEVELS))

    def forward(self, x, kept):
        for level, other in zip(self.layers, reversed(kept)):
            x = level(x, other)
        return x


class UNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder, self.intermediate, self.decoder = Encoder(), Middle(), Decoder()

    def forward(self, x):
        x, kept = self.encoder(x)
        return self.decoder(self.intermediate(x), kept)


class Recurrent(nn.Module):
    def __init__(self):
        super().__init__()
        self.gru = nn.GRU(3 * 128, 256, batch_first=True, bidirectional=True)

    def forward(self, x):
        return self.gru(x)[0]


class Pitch(nn.Module):
    def __init__(self, path):
        super().__init__()
        self.unet, self.cnn = UNet(), nn.Conv2d(16, 3, 3, padding=1)
        self.fc = nn.Sequential(Recurrent(), nn.Linear(512, 360), nn.Identity(), nn.Sigmoid())
        self.load_state_dict(torch.load(path, map_location='cpu', weights_only=True))
        mel = librosa.filters.mel(sr=16000, n_fft=1024, n_mels=128, fmin=30, fmax=8000, htk=True)
        self.register_buffer('mel', torch.from_numpy(mel).float(), persistent=False)
        self.register_buffer('window', torch.hann_window(1024), persistent=False)
        self.register_buffer('cents', F.pad(20 * torch.arange(360) + 1997.3794084376191, (4, 4)), persistent=False)
        self.eval()

    def forward(self, audio, threshold=0.03):
        """Audio (samples,) -> pitch in hertz (frames,)."""
        spectrum = torch.stft(audio[None], 1024, 160, window=self.window, center=True, pad_mode='reflect', return_complex=True).abs()
        x = torch.log((self.mel @ spectrum).clamp(min=1e-5))
        frames = x.shape[-1]
        x = F.pad(x, (0, -frames % 32))
        x = self.cnn(self.unet(x.transpose(1, 2)[:, None])).transpose(1, 2).flatten(2)
        salience = self.fc(x)[0, :frames]
        best = salience.argmax(1)
        around = best[:, None] + torch.arange(9, device=best.device)  # 4 steps on each side, in the padded tables
        weight = F.pad(salience, (4, 4)).gather(1, around)
        hertz = 10 * 2 ** ((weight * self.cents[around]).sum(1) / weight.sum(1) / 1200)
        return torch.where(salience.max(1).values > threshold, hertz, torch.zeros_like(hertz))
