"""Graphics cards: one choice for the language model, one for all the other services.

The cards are read from the computer (nvidia-smi), so there is no identifier to type. The page value gathers
the same fields of each service's own file (view "graphics-cards" in settings_pages.py).
"""
import copy
import subprocess
from tkinter import ttk
import tkinter as tk

from anchored_section_menu import AnchoredSectionMenu
from i18n import tr


def detected():
    """[(number, identifier, name, gigabytes)] of the NVIDIA cards; empty when none is found."""
    try:
        output = subprocess.run(['nvidia-smi', '--query-gpu=index,uuid,name,memory.total', '--format=csv,noheader,nounits'],
                                capture_output=True, text=True, timeout=10,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    cards = []
    for line in output.splitlines():
        parts = [part.strip() for part in line.split(',')]
        if len(parts) == 4 and parts[0].isdigit() and parts[3].isdigit():
            cards.append((int(parts[0]), parts[1], parts[2], round(int(parts[3]) / 1024)))
    return cards


def model_choice(gpu, cards):
    """Number of the card used by the language model, 'all', or None for another setup."""
    excluded = set(gpu.get('disabledGpus') or [])
    left = [card[0] for card in cards if card[0] not in excluded]
    if len(left) > 1:
        return 'all'
    return left[0] if left and gpu.get('mainGpu', left[0]) == left[0] else None


def service_choice(value):
    used = {group.get('gpu_uuid', '') for name, group in value.items() if name != 'Language model'}
    return used.pop() if len(used) == 1 else None


def apply_choices(value, cards, model, service):
    """New page value; None leaves that part as it is."""
    result = copy.deepcopy(value)
    if model is not None:
        llm = result['Language model']
        gpu = dict(llm.get('gpu') or {})
        numbers = [card[0] for card in cards]
        gpu.update(ratio=1.0, mainGpu=numbers[0] if model == 'all' else model, splitStrategy='favorMainGpu',
                   disabledGpus=[] if model == 'all' else [number for number in numbers if number != model])
        llm['gpu'] = gpu
        if 'cuda_visible_devices' in llm:
            llm['cuda_visible_devices'] = next(card[1] for card in cards if card[0] == gpu['mainGpu'])
    if service is not None:
        for name, group in result.items():
            if name != 'Language model':
                group['gpu_uuid'] = service
                if name == 'Memory recall':
                    group['device'] = 'cuda:0'
    return result


def recommended(value, cards):
    """One card: everything on it. Two or more: the language model on the first, the rest on the second."""
    if not cards:
        raise ValueError(tr('No NVIDIA graphics card was found on this computer.'))
    return apply_choices(value, cards, cards[0][0], cards[1 if len(cards) > 1 else 0][1])


class GraphicsCardsPanel(ttk.Frame):
    KEEP = 'Keep the current choice'

    def __init__(self, parent, value, fields, cards=None):
        super().__init__(parent)
        self.base = copy.deepcopy(value)
        self.cards = detected() if cards is None else cards
        box = ttk.LabelFrame(self, text='What Mio needs', padding=8)
        box.pack(fill='x', pady=(0, 10))
        ttk.Label(box, text='Mio’s engine online: one 12 GB graphics card.\n'
                  'Mio’s engine on this computer (LM Studio): one 24 GB graphics card, or two of 12 GB.',
                  wraplength=840, justify='left').pack(fill='x')
        found = ', '.join(f'{name} ({size} GB)' for _number, _identifier, name, size in self.cards)
        ttk.Label(box, text=tr('Found on this computer: ') + (found or tr('no NVIDIA graphics card')), wraplength=840, justify='left',
                  foreground='#94a3b8' if self.cards else '#ff5555').pack(fill='x', pady=(6, 0))
        names = {f'{number + 1} — {name} ({size} GB)': number for number, _identifier, name, size in self.cards}
        self.model_names = dict(names)
        if len(self.cards) > 1:
            self.model_names[tr('All cards together')] = 'all'
        identifiers = {card[0]: card[1] for card in self.cards}
        self.service_names = {label: identifiers[number] for label, number in names.items()}
        self.model = self.choice('Mio’s language model (LM Studio)', self.model_names,
                                 model_choice(value['Language model'].get('gpu') or {}, self.cards),
                                 'Used only when Mio’s engine runs on this computer. “All cards together” is for a model too large for one card.')
        self.service = self.choice('Voice, listening and memory', self.service_names, service_choice(value),
                                   'With two cards, choose the one that does not run the language model: Mio answers without slowing down.')
        self.first = (self.model.get(), self.service.get())
        row = ttk.Frame(self)
        row.pack(anchor='w', pady=10)
        ttk.Button(row, text='Use the recommended setup', command=self.recommend).pack(side='left')
        self.status = ttk.Label(self, text='', wraplength=840, justify='left')
        self.status.pack(fill='x')
        fields.append(((), self.value))

    def choice(self, title, names, current, help_text):
        ttk.Label(self, text=title, font=('Segoe UI', 11, 'bold')).pack(anchor='w', pady=(10, 2))
        variable = tk.StringVar(self, value=next((label for label, real in names.items() if real == current), tr(self.KEEP)))
        AnchoredSectionMenu(self, textvariable=variable, values=tuple(names), state='readonly').pack(anchor='w')
        ttk.Label(self, text=help_text, wraplength=840, foreground='#94a3b8', justify='left').pack(fill='x', pady=(2, 4))
        return variable

    def recommend(self):
        try:
            value = recommended(self.base, self.cards)
        except ValueError as error:
            self.status.configure(text=tr(str(error)), foreground='#ff5555')
            return
        model, service = model_choice(value['Language model']['gpu'], self.cards), service_choice(value)
        self.model.set(next(label for label, real in self.model_names.items() if real == model))
        self.service.set(next(label for label, real in self.service_names.items() if real == service))
        self.first = None  # written even when the names shown did not change
        self.status.configure(text=tr('Recommended setup shown. Save + Reload applies it.'), foreground='#4ade80')

    def value(self):
        now = (self.model.get(), self.service.get())
        if now == self.first:
            return copy.deepcopy(self.base)
        changed = (True, True) if self.first is None else tuple(a != b for a, b in zip(now, self.first))
        return apply_choices(self.base, self.cards, self.model_names.get(now[0]) if changed[0] else None,
                             self.service_names.get(now[1]) if changed[1] else None)
