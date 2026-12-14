"""What is said, without the voice that says it (ContentVec), 50 vectors per second at 16 kHz.

RVC v2 voices were trained on the 12th layer (768 values), v1 voices on the 9th one reduced to 256 values."""
import torch
from torch import nn
from transformers import HubertConfig, HubertModel


class Content(HubertModel):
    def __init__(self, path):
        super().__init__(HubertConfig())
        self.reduction = nn.Linear(768, 256)
        weights = torch.load(path, map_location='cpu', weights_only=True)
        if 'encoder.pos_conv_embed.conv.weight_g' not in self.state_dict():  # name changed in recent versions of PyTorch
            for old, new in (('weight_g', 'parametrizations.weight.original0'), ('weight_v', 'parametrizations.weight.original1')):
                weights['encoder.pos_conv_embed.conv.' + new] = weights.pop('encoder.pos_conv_embed.conv.' + old)
        self.load_state_dict(weights)
        self.eval()

    def forward(self, audio, width):
        layers = super().forward(audio, output_hidden_states=True).hidden_states
        return layers[12] if width == 768 else self.reduction(layers[9])
