"""User cards: identity, recognition and voice samples."""
import copy
import tkinter as tk
from tkinter import ttk
from identity_settings import validate


def assistant_name_field(parent, value):
    from identity_settings import assistant_name, assistant_name_limit
    from context_budget import estimate
    ttk.Label(parent, text='Assistant’s name', font=('Segoe UI', 11, 'bold')).pack(anchor='w', pady=(8, 0))
    variable = tk.StringVar(parent, value=assistant_name(value))
    ttk.Entry(parent, textvariable=variable).pack(fill='x')
    ttk.Label(parent, text='The name of the character. The words that wake her up are set in Voice capture.', wraplength=530).pack(fill='x', pady=(3, 8))
    return variable
    counter = ttk.Label(parent)
    counter.pack(anchor='w')
    def update(*_):
        counter.configure(text=f'Text size: ≈ {estimate(variable.get())} tokens | Fixed maximum: {assistant_name_limit()} tokens')
    variable.trace_add('write', update)
    update()
    ttk.Label(parent, text='Character name used in the prompts and automatic introductions. The app and technical identifiers keep their names. Save + Reload applies it. Voice commands are set separately. The name counts in every block where it appears; a value over a limit is refused.', wraplength=530).pack(fill='x', pady=(3, 8))
    return variable


class IdentityPanel(ttk.Frame):
    def __init__(self, parent, value, fields, include_assistant=True):
        super().__init__(parent)
        self.base = copy.deepcopy(value)
        self.variables, self.maps = {}, {}
        if include_assistant:
            self.variables['assistant_name'] = assistant_name_field(self, value)
        ttk.Label(self, text='These values are shared by the chat, the profiles and the memory. Save stores them and refreshes the names shown; Save + Reload applies them.', wraplength=530).pack(fill='x', pady=8)
        # simple: names and pronunciation only; the profile key and the matching tables stay in the file.
        for key, label in [('user_name', 'Main user’s name — shown in the chat and used for messages')]:
            ttk.Label(self, text=label, wraplength=530).pack(anchor='w', pady=(8, 0))
            variable = tk.StringVar(self, value=value[key])
            ttk.Entry(self, textvariable=variable).pack(fill='x')
            self.variables[key] = variable
        ttk.Label(self, text='Other spellings of the main user’s name — one per line').pack(anchor='w', pady=(8, 0))
        self.names = tk.Text(self, height=3, wrap='word')
        self.names.pack(fill='x')
        self.names.insert('1.0', '\n'.join(value['principal_names']))
        for key, label in [('display_aliases', 'Recognized names → names shown in events'), ('chat_labels', 'Event names → chat labels'), ('reply_name_replacements', 'Spelling and pronunciation in replies — source → replacement'), ('memory_entity_aliases', 'Names → memory matching keys')][2:3]:
            box = ttk.LabelFrame(self, text=label, padding=8)
            box.pack(fill='x', pady=8)
            body = ttk.Frame(box)
            body.pack(fill='x')
            rows = []
            self.maps[key] = rows
            for source, target in value[key].items():
                self.add_row(body, rows, source, target)
            ttk.Button(box, text='Add a pair', command=lambda body=body, rows=rows: self.add_row(body, rows)).pack(anchor='w', pady=4)
        fields.append(((), self.value))

    def add_row(self, body, rows, source='', target=''):
        row = ttk.Frame(body)
        row.pack(fill='x', pady=2)
        first, second = tk.StringVar(self, value=source), tk.StringVar(self, value=target)
        ttk.Entry(row, textvariable=first).pack(side='left', fill='x', expand=True)
        ttk.Label(row, text=' → ').pack(side='left')
        ttk.Entry(row, textvariable=second).pack(side='left', fill='x', expand=True)
        item = (first, second)
        rows.append(item)
        def remove():
            rows.remove(item)
            row.destroy()
        ttk.Button(row, text='Remove', command=remove).pack(side='left', padx=4)

    def value(self):
        result = copy.deepcopy(self.base)
        result.update({key: variable.get().strip() for key, variable in self.variables.items()})
        result['principal_names'] = [name.strip() for name in self.names.get('1.0', 'end-1c').splitlines() if name.strip()]
        for key, rows in self.maps.items():
            mapping = {}
            for first, second in rows:
                source, target = first.get().strip(), second.get().strip()
                if not source and not target:
                    continue
                if source in mapping:
                    raise ValueError('Same source used twice: ' + source)
                mapping[source] = target
            result[key] = mapping
        return validate(result)


class RecognitionContextPanel(ttk.Frame):
    def __init__(self, parent, value, fields, voices=None):
        super().__init__(parent)
        self.base = copy.deepcopy(value)
        self.people = []
        self.voice_rows = []
        self.voices = voices
        from recognition_config import field_limits
        from context_budget import estimate
        caps = field_limits()
        ttk.Label(self, text='Up to 4 people Mio knows.', wraplength=530).pack(fill='x', pady=8)
        plain_labels = {'Name': 'Name', 'Other spellings (separated by commas)': 'Other ways to write the name (separated by commas)',
                        'Text about this person': 'What Mio knows about this person', 'Birth date (DD/MM/YYYY — optional)': 'Birth date (optional, DD/MM/YYYY)'}
        names = list(dict.fromkeys(value.get('aliases', {}).values()))
        names.extend(name for name in value.get('person_texts', {}) if name not in names)
        names.extend(name for name in value.get('person_birth_dates', {}) if name not in names)
        if voices is not None:
            for profile in voices['profiles']:
                if profile['role'] != 'assistant':
                    resolved = value.get('aliases', {}).get(profile['name'].casefold(), profile['name'])
                    if resolved not in names:
                        raise ValueError('Voice profile without a matching card: ' + profile['name'] + '. Add its name to the other spellings first.')
        if len(names) > 4:
            raise ValueError('More than 4 people are set up: reduce them before editing this page.')
        for index in range(4):
            name = names[index] if index < len(names) else ''
            from i18n import tr
            box = ttk.LabelFrame(self, text=tr('Person') + ' ' + str(index + 1), padding=8)
            box.pack(fill='x', pady=5)
            variants = ', '.join(key for key, target in value.get('aliases', {}).items() if target == name)
            variables = []
            for label, initial in [('Name', name), ('Other spellings (separated by commas)', variants), ('Text about this person', value.get('person_texts', {}).get(name, '')), ('Birth date (DD/MM/YYYY — optional)', value.get('person_birth_dates', {}).get(name, ''))]:
                variable = tk.StringVar(self, value=initial)
                ttk.Label(box, text=plain_labels[label]).pack(anchor='w')
                if label in ('Name', 'Text about this person'):
                    maximum = caps['name_tokens' if label == 'Name' else 'text_tokens']
                    allowed = self.register(lambda proposed, limit=maximum: estimate(proposed) <= limit)
                    entry = ttk.Entry(box, textvariable=variable, validate='key', validatecommand=(allowed, '%P'))
                    entry.pack(fill='x')
                    counter = ttk.Label(box, text='', foreground='#9ca3af')
                    def refresh(*args, var=variable, widget=counter, limit=maximum):
                        used = estimate(var.get())
                        widget.configure(text=f'Text size: ≈ {used} tokens  |  Fixed maximum: {limit} tokens',
                                         foreground='#ff5555' if used > limit else '#9ca3af')
                    variable.trace_add('write', refresh)
                    refresh()
                elif label.startswith('Birth date'):
                    allowed = self.register(lambda proposed: len(proposed) <= caps['date_characters']
                                            and all(c.isdigit() or c == '/' for c in proposed))
                    ttk.Entry(box, textvariable=variable, validate='key', validatecommand=(allowed, '%P')).pack(fill='x')
                else:
                    ttk.Entry(box, textvariable=variable).pack(fill='x')
                if label == 'Text about this person':
                    ttk.Label(box, text='Short note in your own words: their job, their tastes, how to talk to them… Mio receives it '
                              'with each message while she recognizes this person by voice or camera. Empty: nothing is added. '
                              'If Mio uses an online model, the note is sent to it too.',
                              wraplength=500, foreground='#94a3b8', justify='left').pack(anchor='w', pady=(2, 4))
                variables.append(variable)
            self.people.append((name, variables))
            if voices is not None:
                ttk.Label(box, text='Voice recordings: needed to talk to Mio with the microphone. She answers only the voices she knows.',
                          wraplength=500, foreground='#94a3b8', justify='left').pack(anchor='w', pady=(4, 2))
                from voice_samples import VoiceSamples
                from settings_store import ROOT
                matches = [profile for profile in voices['profiles'] if profile['role'] != 'assistant' and value.get('aliases', {}).get(profile['name'].casefold(), profile['name']) == name] if name else []
                if len(matches) > 1:
                    raise ValueError('Several voice profiles point to the same person: ' + name)
                profile = copy.deepcopy(matches[0]) if matches else None
                samples = VoiceSamples(box, ROOT / 'Speechbrain/profiles.json', profile['reference_files'] if profile else [], name or 'New person')
                samples.pack(fill='x')
                role = tk.StringVar(self, value=profile['role'] if profile else 'adult')
                prompt = tk.StringVar(self, value=(profile.get('prompt') or '') if profile else '')
                enabled = tk.BooleanVar(self, value=profile['authorized'] if profile else True)
                own = profile.get('match_threshold') if profile else None
                threshold = tk.StringVar(self, value='' if own is None else str(own))
                self.voice_rows.append((variables, profile, samples, role, prompt, enabled, threshold))
        self.settings = {}
        if voices is None:
            for key, label in [('face_template', 'Face recognition sentence — keep {names}'), ('speaker_template', 'Current interlocutor (voice and text) — keep {names}'), ('ignored_names', 'Names to ignore (separated by commas)'), ('self_voice_names', 'Names of the assistant’s own voice to ignore (separated by commas)')]:
                ttk.Label(self, text=label).pack(anchor='w', pady=(8, 0))
                initial = value.get(key, '')
                variable = tk.StringVar(self, value=', '.join(initial) if isinstance(initial, list) else initial)
                ttk.Entry(self, textvariable=variable).pack(fill='x')
                self.settings[key] = variable
        self.initial = self.snapshot()
        fields.append(((), self.value))

    def voice_value(self):
        result = copy.deepcopy(self.voices)
        profiles = [profile for profile in result['profiles'] if profile['role'] == 'assistant']
        for variables, old, samples, role, prompt, enabled, threshold in self.voice_rows:
            name = variables[0].get().strip()
            if not name:
                if samples.get():
                    raise ValueError('A name is required for the voice samples.')
                continue
            profile = copy.deepcopy(old) if old else {}
            # The voice keeps its own name while the card still lists it; otherwise it takes the name of the card.
            spellings = {item.strip().casefold() for item in (name + ',' + variables[1].get()).split(',')}
            profile.update(name=old['name'] if old and old['name'].casefold() in spellings else name, reference_files=samples.get(), role=role.get().strip(), prompt=prompt.get().strip() or None, authorized=enabled.get())
            if profile['role'] == 'assistant':
                raise ValueError('The assistant role is reserved for Mio’s own voice, outside the four people.')
            text = threshold.get().strip().replace(',', '.')
            if not text:
                profile.pop('match_threshold', None)
            else:
                try:
                    profile['match_threshold'] = float(text)
                except ValueError as error:
                    raise ValueError('Voice threshold of ' + name + ': a number from -1 to 1, or empty.') from error
            profiles.append(profile)
        result['profiles'] = profiles
        return result

    def snapshot(self):
        return ([tuple(variable.get() for variable in variables) for _, variables in self.people],
                {key: variable.get() for key, variable in self.settings.items()})

    def value(self):
        if self.snapshot() == self.initial:
            from recognition_config import validate
            return validate(copy.deepcopy(self.base))
        result = copy.deepcopy(self.base)
        aliases, texts, birthdays, used = {}, {}, {}, set()
        for old_name, variables in self.people:
            name, variants, text, birthday = (variable.get().strip() for variable in variables)
            if not name:
                if variants or text or birthday:
                    raise ValueError('A name is required for each text or spelling entered.')
                continue
            if name.casefold() in used:
                raise ValueError('Each person needs a different name.')
            used.add(name.casefold())
            for alias in [name] + variants.split(','):
                alias = alias.strip().casefold()
                if alias and alias in aliases and aliases[alias] != name:
                    raise ValueError('A spelling cannot point to two people: ' + alias)
                if alias:
                    aliases[alias] = name
            texts[name] = text
            if birthday:
                birthdays[name] = birthday
        result.update(aliases=aliases, person_texts=texts, person_birth_dates=birthdays)
        for key, variable in self.settings.items():
            text = variable.get().strip()
            if key.endswith('_names'):
                result[key] = [item.strip() for item in text.split(',') if item.strip()]
            else:
                try:
                    text.format(names='Personne')
                except (KeyError, ValueError, IndexError) as error:
                    raise ValueError('Only the {names} placeholder is allowed in these sentences.') from error
                result[key] = text
        from recognition_config import validate
        return validate(result)


def validate_people(value):
    from identity_settings import validate
    from recognition_config import validate as recognition
    from reglages_audio import profiles
    validate(value['Identity'])
    from identity_settings import IDENTITY, assistant_name, validate_assistant_context
    if assistant_name(value['Identity']) != assistant_name(IDENTITY):
        validate_assistant_context(value['Identity'])
    recognition(value['People'])
    profiles(value['Voices'])
    people = {name.casefold() for name in value['People'].get('aliases', {}).values()}
    voices = value['Voices']['profiles']
    human = [p for p in voices if p['role'] != 'assistant']
    if len(human) > 4:
        raise ValueError('Up to 4 people; Mio’s own voice is separate.')
    resolved_names = set()
    for profile in human:
        name = value['People']['aliases'].get(profile['name'].casefold(), profile['name'])
        if name.casefold() in resolved_names:
            raise ValueError('Only one voice card per person: ' + name)
        resolved_names.add(name.casefold())
        if name.casefold() not in people:
            raise ValueError('Voice profile without a person card: ' + profile['name'])
    return value


class PeoplePanel(ttk.Frame):
    def __init__(self, parent, value, fields):
        super().__init__(parent)
        self.base = copy.deepcopy(value)
        self.assistant_name = assistant_name_field(self, value['Identity'])
        self.people = RecognitionContextPanel(self, value['People'], [], voices=value['Voices'])
        self.people.pack(fill='x')
        # Name matching, pronunciation and profile keys: Advanced tab only (kept unchanged on the everyday page).
        self.identity = IdentityPanel(self, value['Identity'], [], include_assistant=False)
        fields.append(((), self.value))

    def value(self):
        voices = self.people.voice_value()
        identity = self.identity.value()
        identity['assistant_name'] = self.assistant_name.get().strip()
        return validate_people({'Identity': identity, 'People': self.people.value(), 'Voices': voices})
