"""Visible model-ID hints which never become saved configuration values."""

# Shown in yellow above the choice of Mio's model: her page and Quick setup.
MODEL_WARNING = ('Important: to use all of Mio’s features, choose a model at least as capable as Gemini 3.6 Flash or GPT-6 Sol, with Thi'
                 'nking effort on Low. Online is the easiest, and one 12 GB graphics card is then enough. On your PC, it is only really '
                 'good with large graphics cards: 24 GB, or two cards of 12 GB, is the minimum to run Mio entirely locally, with a light'
                 'er model. A lighter model can talk, but it makes more mistakes: knowing whether you are talking to her, asking to spea'
                 'k, keeping her personality, changing outfit.')
WARNING_COLOR = '#fcd34d'


def model_hint(provider, key):
    examples = {
        'gpt': {'llm_model': 'gpt-6-luna', 'tts_model': 'gpt-4o-mini-tts', 'tts_voice': 'coral'},
        'gemini': {'llm_model': 'gemini-3.8-flash', 'tts_model': 'gemini-3.8-flash-tts', 'tts_voice': 'Kore'},
    }
    example = examples.get(provider, {}).get(key)
    if not example:
        return ''
    purpose = {'llm_model': 'reply model API ID', 'tts_model': 'speech model API ID',
               'tts_voice': 'API voice name'}[key]
    return f'Enter the {purpose}. Example: {example}\nUse an ID available to your API account.'


def install_hint(widget, hint):
    showing = False
    foreground = widget.cget('foreground')
    def show(_event=None):
        nonlocal showing
        if not widget.get('1.0', 'end-1c'):
            widget.insert('1.0', hint)
            widget.configure(foreground='#64748b')
            showing = True
    def hide(_event=None):
        nonlocal showing
        if showing:
            widget.delete('1.0', 'end')
            widget.configure(foreground=foreground)
            showing = False
    def value():
        return '' if showing else widget.get('1.0', 'end-1c')
    widget.bind('<FocusIn>', hide, add='+')
    widget.bind('<FocusOut>', show, add='+')
    show()
    return value
