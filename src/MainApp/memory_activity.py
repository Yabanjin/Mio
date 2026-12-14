"""Display memory extraction and journal summaries as simple user states; details and errors stay in the logs."""
import json

WAITING, WORKING, DONE, FAILED = '#9ca3af', '#fcd34d', '#86efac', '#fca5a5'

# Stage sent by the memory tasks -> (text, colour). Stages not listed stay in the logs only.
STATES = {
    'Extraction started': ('Memory: extracting\n', WORKING),
    'Extraction batch saved': ('Memory: extraction done\n', DONE),
    'No memory proposed': ('Memory: nothing to keep\n', WAITING),
    'Extraction paused': ('Memory: waiting\n', WAITING),
    'Queued': ('Memory: queued\n', WAITING),
    'Source back in the queue': ('Memory: queued\n', WAITING),
    'Error — will retry': ('Memory: extraction failed\nretrying', FAILED),
    'Invalid format — limited retry': ('Memory: extraction failed\nretrying', FAILED),
    'Truncated reply': ('Memory: extraction failed\nretrying', FAILED),
    'Recall error': ('Memory: recall failed\nsee the logs', FAILED),
    'Journal summary started': ('Memory: summarizing journal\n', WORKING),
    'Daily summary started': ('Memory: summarizing journal\n', WORKING),
    'Journal summary saved': ('Memory: journal summarized\n', DONE),
    'Daily summary saved': ('Memory: journal summarized\n', DONE),
    'Journal summary paused': ('Memory: waiting\n', WAITING),
    'Journal summary error': ('Memory: journal summary failed\nsee the logs', FAILED),
    'Memory stuck': ('Memory: stuck\nsee the logs', FAILED),
    'Memory working again': ('Memory: waiting\n', WAITING),
}


def update(label, event):
    stage = event.get('stage','')
    if stage == 'Memory worker started':
        try:
            pending = int(json.loads(event.get('text') or '{}').get('pending') or 0)
        except (ValueError, TypeError, AttributeError):
            pending = 0
        label.configure(text=f'Memory: waiting\n{pending} in queue' if pending else 'Memory: waiting\n', fg=WAITING)
        return
    # "Extraction batch saved" follows "No memory proposed": keep "nothing to keep" for that batch.
    if stage == 'Extraction started':
        label._mio_nothing_kept = False
    elif stage == 'No memory proposed':
        label._mio_nothing_kept = True
    elif stage == 'Extraction batch saved' and getattr(label, '_mio_nothing_kept', False):
        return
    state = STATES.get(stage)
    if state:
        label.configure(text=state[0], fg=state[1])


def stopped(label):
    label.configure(text='No memory to process\n',fg=WAITING)
