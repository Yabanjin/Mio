"""RVC voice, v1 or v2: content and pitch in, sound out. Built from the layers MeloTTS already provides."""
import math

import torch
from melo import attentions, modules
from torch import nn
from torch.nn import functional as F


class TextEncoder(nn.Module):
    def __init__(self, width, inter, hidden, filters, heads, layers, kernel, dropout):
        super().__init__()
        self.scale = math.sqrt(hidden)
        self.emb_phone, self.emb_pitch = nn.Linear(width, hidden), nn.Embedding(256, hidden)
        self.encoder = attentions.Encoder(hidden, filters, heads, layers, kernel, float(dropout), window_size=10)
        self.proj = nn.Conv1d(hidden, inter * 2, 1)

    def forward(self, content, pitch, mask):
        x = F.leaky_relu((self.emb_phone(content) + self.emb_pitch(pitch)) * self.scale, 0.1).transpose(1, 2)
        return self.proj(self.encoder(x * mask, mask)).chunk(2, 1)


class Source(nn.Module):
    """Sine wave at the wanted pitch, faint noise elsewhere."""

    def __init__(self, rate):
        super().__init__()
        self.rate, self.l_linear = rate, nn.Linear(1, 1)

    def forward(self, hertz, upsampling):
        hertz = hertz.repeat_interleave(upsampling, 1)
        voiced = (hertz > 0).float()
        phase = torch.cumsum(hertz.double() / self.rate, 1) % 1
        wave = 0.1 * torch.sin(2 * math.pi * phase).float() * voiced
        noise = torch.randn_like(hertz) * (0.003 * voiced + 0.1 / 3 * (1 - voiced))
        return torch.tanh(self.l_linear((wave + noise)[..., None])).transpose(1, 2)


class Decoder(nn.Module):
    def __init__(self, inter, kernels, dilations, rates, channels, up_kernels, condition, rate):
        super().__init__()
        self.upsampling, self.kernels = math.prod(rates), len(kernels)
        self.conv_pre, self.cond = nn.Conv1d(inter, channels, 7, padding=3), nn.Conv1d(condition, channels, 1)
        self.m_source = Source(rate)
        self.ups, self.noise_convs, self.resblocks = nn.ModuleList(), nn.ModuleList(), nn.ModuleList()
        for level, (up, kernel) in enumerate(zip(rates, up_kernels)):
            channels //= 2
            self.ups.append(nn.ConvTranspose1d(channels * 2, channels, kernel, up, padding=(kernel - up) // 2))
            stride = math.prod(rates[level + 1:])
            self.noise_convs.append(nn.Conv1d(1, channels, stride * 2, stride, padding=stride // 2) if stride > 1
                                    else nn.Conv1d(1, channels, 1))
            self.resblocks.extend(modules.ResBlock1(channels, k, d) for k, d in zip(kernels, dilations))
        self.conv_post = nn.Conv1d(channels, 1, 7, padding=3, bias=False)

    def forward(self, x, hertz, condition):
        source = self.m_source(hertz, self.upsampling)
        x = self.conv_pre(x) + self.cond(condition)
        for level, up in enumerate(self.ups):
            x = up(F.leaky_relu(x, 0.1)) + self.noise_convs[level](source)
            first = level * self.kernels
            x = sum(block(x) for block in self.resblocks[first:first + self.kernels]) / self.kernels
        return torch.tanh(self.conv_post(F.leaky_relu(x)))


class Flow(nn.Module):
    def __init__(self, inter, hidden, condition):
        super().__init__()
        self.flows = nn.ModuleList(layer for _ in range(4) for layer in (
            modules.ResidualCouplingLayer(inter, hidden, 5, 1, 3, gin_channels=condition, mean_only=True), modules.Flip()))

    def forward(self, x, mask, condition):
        for layer in reversed(self.flows):
            x = layer(x, mask, g=condition, reverse=True)
        return x


def fold_weight_norm(weights):
    """The training keeps each weight as a length (g) and a direction (v); speaking only needs their product."""
    result = {}
    for name, value in weights.items():
        value = value.float()
        if name.endswith('weight_g'):
            direction = weights[name[:-1] + 'v'].float()
            result[name[:-2]] = value * direction / direction.norm(dim=(1, 2), keepdim=True)
        elif not name.endswith('weight_v'):
            result[name] = value
    return result


class Voice(nn.Module):
    def __init__(self, saved):
        super().__init__()
        (_, _, inter, hidden, filters, heads, layers, kernel, dropout, _, kernels, dilations, rates, channels, up_kernels,
         speakers, condition, self.rate) = saved['config']
        self.width = saved['weight']['enc_p.emb_phone.weight'].shape[1]  # 256 for v1, 768 for v2
        self.enc_p = TextEncoder(self.width, inter, hidden, filters, heads, layers, kernel, dropout)
        self.dec = Decoder(inter, kernels, dilations, rates, channels, up_kernels, condition, self.rate)
        self.flow = Flow(inter, hidden, condition)
        self.emb_g = nn.Embedding(speakers, condition)
        for module in self.modules():
            if hasattr(module, 'weight_g'):
                torch.nn.utils.remove_weight_norm(module)
        self.load_state_dict(fold_weight_norm(saved['weight']))
        self.eval()

    def forward(self, content, pitch, hertz):
        """Content (1, frames, width), pitch step 1-255 and hertz (1, frames) -> samples at self.rate."""
        mask = content.new_ones(1, 1, content.shape[1])
        condition = self.emb_g(pitch.new_zeros(1))[..., None]
        mean, spread = self.enc_p(content, pitch, mask)
        x = mean + torch.exp(spread) * torch.randn_like(mean) * 0.66666
        return self.dec(self.flow(x, mask, condition), hertz, condition)[0, 0]
