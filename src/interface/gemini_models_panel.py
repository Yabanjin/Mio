"""Explicit Gemini catalogue loading; the selected ID uses the normal page save."""
import queue
import threading
import tkinter as tk
from tkinter import ttk
from microphone_settings import StatusLabel
from anchored_section_menu import AnchoredSectionMenu  # list drawn inside the window (4K and zoom safe)


class GeminiModelPicker(ttk.Frame):
    def __init__(self, parent, value, config):
        super().__init__(parent)
        self.config_snapshot = config
        self.selected = tk.StringVar(value=value)
        self.box = AnchoredSectionMenu(self, textvariable=self.selected, state='readonly')
        self.box.pack(fill='x')
        ttk.Entry(self, textvariable=self.selected).pack(fill='x', pady=(3, 0))  # type an identifier not listed
        self.button = ttk.Button(self, text='Load available models', command=self.load)
        self.button.pack(anchor='w', pady=4)
        self.status = StatusLabel(self, text='Choose a model in the list or type its identifier. '
                                'Save stores the choice; Save + Reload applies it. '
                                'The list does not guarantee availability or quota.', wraplength=510)
        self.status.pack(fill='x')
        self.results = queue.Queue()

    def get(self):
        return self.selected.get().strip()

    def load(self):
        from online_services import credential
        try:
            key = credential('gemini', self.config_snapshot())
            if not key:
                raise ValueError('Save your Gemini API key before loading the list.')
        except (ValueError, OSError, KeyError) as error:
            self.status.configure(text=str(error))
            return
        self.button.configure(state='disabled')
        self.status.configure(text='Loading Gemini models…')

        def fetch():
            import requests
            try:
                models, seen, token = set(), set(), ''
                while True:
                    params = {'pageSize': 1000}
                    if token:
                        params['pageToken'] = token
                    with requests.get('https://generativelanguage.googleapis.com/v1beta/models',
                                      headers={'x-goog-api-key': key}, params=params,
                                      timeout=(10, 30), allow_redirects=False) as response:
                        if response.status_code != 200:
                            raise ValueError('Gemini list unavailable (HTTP %s). Check the key and permissions, or try again later.' % response.status_code)
                        data = response.json()
                    for model in data.get('models', []):
                        name = model.get('name', '').removeprefix('models/')
                        if name.startswith('gemini-') and 'generateContent' in model.get('supportedGenerationMethods', []) and not any(part in name for part in ('tts', 'image', 'robotics', 'computer-use')):
                            models.add(name)
                    token = data.get('nextPageToken', '')
                    if not token:
                        break
                    if token in seen:
                        raise ValueError('Invalid Gemini pagination; list not applied.')
                    seen.add(token)
                self.results.put((sorted(models), None))
            except requests.RequestException:
                self.results.put((None, 'Could not reach Gemini, or it timed out.'))
            except (ValueError, TypeError, AttributeError) as error:
                self.results.put((None, str(error) if isinstance(error, ValueError) and not isinstance(error, requests.exceptions.JSONDecodeError) else 'Invalid Gemini catalogue response.'))

        threading.Thread(target=fetch, name='Gemini-Catalogue', daemon=True).start()
        self.after(100, self.poll)

    def poll(self):
        try:
            models, error = self.results.get_nowait()
        except queue.Empty:
            self.after(100, self.poll)
            return
        self.button.configure(state='normal')
        if error:
            self.status.configure(text=error)
            return
        self.box.configure(values=models)
        self.status.configure(text=f'{len(models)} chat models listed. Choose one in the list, then Save + Reload. '
                              'No model is selected automatically; availability and quotas are not guaranteed.')
