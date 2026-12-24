"""On-demand ChatGPT account settings; workers never access Tk widgets."""
import queue
import threading
from tkinter import ttk
from microphone_settings import StatusLabel
from anchored_section_menu import AnchoredSectionMenu
from i18n import tr
import tkinter as tk
import webbrowser
from chatgpt_plan import invoke


class ChatGPTPlanPanel(ttk.LabelFrame):
    def __init__(self, parent, value, fields, rerender, get_value):
        super().__init__(parent, text='GPT connection', padding=8)
        self.events = queue.Queue()
        self.busy = False
        self.closed = False
        self.timer = None
        self.mode = tk.StringVar(value='ChatGPT plan' if value.get('connection_mode') == 'chatgpt_plan' else 'Standard API key')
        mode = AnchoredSectionMenu(self, state='readonly', textvariable=self.mode, values=['Standard API key', 'ChatGPT plan'], shown=tr)
        mode.pack(fill='x')
        fields.append((('connection_mode',), lambda: 'chatgpt_plan' if self.mode.get() == 'ChatGPT plan' else 'api'))
        mode.bind('<<ComboboxSelected>>', lambda event: rerender(get_value()))
        self.model = tk.StringVar(value=value.get('chatgpt_model', ''))
        fields.append((('chatgpt_model',), self.model.get))
        self.notice = StatusLabel(self, text='Not connected yet.', wraplength=510)
        self.notice.pack(fill='x', pady=6)
        self.account_ids = {}
        self.account = tk.StringVar()
        self.accounts = AnchoredSectionMenu(self, state='readonly', textvariable=self.account)
        self.accounts.pack(fill='x', pady=3)
        self.accounts.bind('<<ComboboxSelected>>', self.select_account)
        self.buttons = []
        self.button('Continue with ChatGPT', lambda: self.run('login', account=self.account_ids.get(self.account.get())))
        self.button('Add another account', lambda: self.run('login'))
        self.button('Load available models', lambda: self.run('models'))
        self.models = AnchoredSectionMenu(self, state='readonly')
        self.models.pack(fill='x', pady=4)
        self.model_ids = {}
        self.models.bind('<<ComboboxSelected>>', lambda event: self.model.set(self.model_ids[self.models.get()]))
        ttk.Label(self, textvariable=self.model).pack(anchor='w')
        if value.get('connection_mode') == 'chatgpt_plan':
            from effort_field import EffortField
            from online_services import REPLY_TOKENS
            self.effort = EffortField(self, value.get('model_efforts'), lambda: 'chatgpt_plan', self.model.get, lambda: REPLY_TOKENS)
            self.effort.pack(fill='x')
            self.model.trace_add('write', self.effort.refresh)
            fields.append((('model_efforts',), self.effort.value))
        self.button('Disconnect selected account', lambda: self.run('logout'))
        ttk.Button(self, text='ChatGPT usage and access limits', command=lambda: webbrowser.open('https://chatgpt.com/settings/usage')).pack(anchor='w', pady=3)
        ttk.Label(self, text='Click “Continue with ChatGPT” and sign in, then “Load available models” and choose one. '
                  'Uses your own ChatGPT Plus or Pro account, no API key.',
                  wraplength=510, justify='left').pack(fill='x', pady=6)
        ttk.Label(self, text='Use the limits of your ChatGPT account. Keep “Local Mio voice” for the voice.',
                  wraplength=510, justify='left').pack(fill='x', pady=6)
        self.bind('<Destroy>', self.destroyed, add='+')
        self.run('status')

    def button(self, text, command):
        widget = ttk.Button(self, text=text, command=command)
        widget.pack(anchor='w', pady=3)
        self.buttons.append(widget)

    def select_account(self, event):
        self.model.set('')
        self.models.set('')
        self.models.configure(values=[])
        self.run('select', account=self.account_ids[self.account.get()])

    def run(self, action, **payload):
        if self.busy or self.closed:
            return
        self.busy = True
        for widget in self.buttons:
            widget.configure(state='disabled')
        self.accounts.configure(state='disabled')
        self.notice.configure(text='Authorize Mio in the browser…' if action == 'login' else 'Working…')
        def worker():
            try:
                result = invoke(action, **payload)
            except Exception as error:
                result = {'error': str(error) if isinstance(error, ValueError) else 'ChatGPT connection failed.'}
            self.events.put((action, result))
        threading.Thread(target=worker, daemon=True).start()
        self.timer = self.after(150, self.poll)

    def poll(self):
        self.timer = None
        if self.closed:
            return
        try:
            action, result = self.events.get_nowait()
        except queue.Empty:
            self.timer = self.after(150, self.poll)
            return
        self.busy = False
        for widget in self.buttons:
            widget.configure(state='normal')
        self.accounts.configure(state='readonly')
        if result.get('error'):
            self.notice.configure(text=result['error'])
            return
        if action == 'models':
            if hasattr(self, 'effort'):
                from effort_field import plan_levels
                self.effort.announce('chatgpt_plan', plan_levels(result['models']))
            self.model_ids = {item['name'] + ' / ' + item['slug']: item['slug'] for item in result['models']}
            self.models.configure(values=list(self.model_ids))
            chosen = next((name for name, slug in self.model_ids.items() if slug == self.model.get()), None)
            if not chosen:
                chosen = next((name for name, slug in self.model_ids.items()
                               if any(part in slug.lower() for part in ('luna', 'mini', 'nano', 'light'))), None)
            if chosen:
                self.models.set(chosen)
                self.model.set(self.model_ids[chosen])
            self.notice.configure(text='Models loaded. Choose one, then Save and Reload Mio.' if self.model_ids else 'No models available for this account.')
        else:
            if action in ('login', 'select'):
                self.model.set('')
                self.models.set('')
                self.models.configure(values=[])
            self.account_ids = {item['label']: item['id'] for item in result.get('accounts', [])}
            self.accounts.configure(values=list(self.account_ids))
            self.account.set(next((label for label, key in self.account_ids.items() if key == result.get('active')), ''))
            self.notice.configure(text=('Connected: ' + result.get('email', '')) if result.get('connected') else 'Disconnected. Continue with ChatGPT to connect.')
            if result.get('warning'):
                self.notice.configure(text=result['warning'])

    def destroyed(self, event):
        if event.widget is self:
            self.closed = True
            if self.timer:
                self.after_cancel(self.timer)
