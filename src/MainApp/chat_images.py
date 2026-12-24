"""Bounded images for the current typed turn only; later turns keep Mio's written note of each picture."""
import base64
import io
import re
import math
import logging
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
DIRECTORY = ROOT / 'logs/chat-images'
MAX_SIDE = 896  # Encoder view size; originals are retained until sending.
MAX_IMAGES = 3
MAX_BYTES = 8 * 1024 * 1024
# Tokens used by one 896 x 896 view, per model architecture reported by LM Studio:
# Gemma 3 encodes a view in 256 tokens; Qwen vision models use 28-pixel patches (32 x 32 = 1024 tokens).
# Unknown architectures are counted like Qwen (1024) so the image budget is never exceeded.
VIEW_TOKENS = {'gemma3': 256}
DEFAULT_VIEW_TOKENS = 1024
IMAGE_TOKENS = 256  # set by require_model() for the model currently loaded

NOTE_TOKENS = 120  # Mio's own note of one picture, kept in the chat history instead of the pixels
NOTE_RESERVE = NOTE_TOKENS * MAX_IMAGES  # added to the reply length of a turn with pictures
NOTE_CHARS = NOTE_TOKENS * 4  # about four characters per token


def note_instruction(count):
    """Sent only with pictures, next to the user's message."""
    return ('After your reply, end with ' + ('<photo>…</photo>: a' if count == 1 else 'one <photo>…</photo> per picture, in order: each a')
            + ' private note of what the picture shows, 80 words at most: subject, objects, colours, positions, readable text. '
            'Only what is visible. Never mention this note: it is all you will keep of the picture.\n')


_NOTE_NAME = r'(?:photo|image|img|picture)s?(?:\s*(?:id|no?|number)?\s*[=#°_.-]?\s*"?\d+"?)?\s*'
# Asked for: <photo>…</photo>. Also accepted, as models write them: <image>, <photo 1>, [photo], [[img]], [IMG: …].
_NOTE_TAG = re.compile(r'<\s*(?P<a>/?)\s*' + _NOTE_NAME + r'>|\[\[\s*(?P<b>/?)\s*' + _NOTE_NAME + r'\]\]'
                       r'|(?<!\[)\[\s*(?P<c>/?)\s*' + _NOTE_NAME + r'\]'
                       r'|(?P<inline><|\[\[|(?<!\[)\[)\s*' + _NOTE_NAME + r':', re.I)
_NOTE_START = re.compile(r'(?:<|\[\[?)\s*/?\s*(?P<word>[a-z]*)(?P<rest>[^a-z<>\[\]:][^<>\[\]:]{0,12}\]?)?', re.I)
_NOTE_WORDS = ('photos', 'images', 'imgs', 'pictures')


def _may_be_tag(text):
    found = _NOTE_START.fullmatch(text)
    if not found and text.endswith(']'):
        found = _NOTE_START.fullmatch(text[:-1])  # [[photo] waits for its second bracket
    word = found.group('word').lower() if found else None
    return word is not None and any(name.startswith(word) for name in _NOTE_WORDS)


class NoteFilter:
    """Take the <photo> notes out of a streamed reply, so that voice, chat and avatar never receive them."""

    def __init__(self, count):
        self.count = count
        self.buffer = ''
        self.inside = False
        self.closing = ''  # end of a note written inside its tag: [IMG: …]
        self.spoken = False
        self.found = []

    def feed(self, chunk):
        self.buffer += chunk
        shown = ''
        while True:
            if self.closing:
                at = self.buffer.find(self.closing)
                if at < 0:
                    break
                self.found.append(self.buffer[:at])
                self.buffer = self.buffer[at + len(self.closing):]
                self.inside, self.closing = False, ''
                continue
            tag = _NOTE_TAG.search(self.buffer)
            if not tag:
                break
            before, self.buffer = self.buffer[:tag.start()], self.buffer[tag.end():]
            if self.inside:
                self.found.append(before)
            else:
                shown += before
            # A second opening tag also ends the note before it; a closing tag alone is dropped.
            self.inside = not (tag.group('a') or tag.group('b') or tag.group('c'))
            self.closing = {'<': '>', '[': ']', '[[': ']]'}.get(tag.group('inline'), '')
        if not self.inside:
            # Hold only what may be the beginning of a tag.
            start = max(self.buffer.rfind('<'), self.buffer.rfind('['))
            if start > 0 and self.buffer[start - 1:start + 1] == '[[':
                start -= 1
            cut = start if start >= 0 and _may_be_tag(self.buffer[start:]) else len(self.buffer)
            shown += self.buffer[:cut]
            self.buffer = self.buffer[cut:]
        self.spoken = self.spoken or bool(shown.strip())
        return shown

    def flush(self):
        rest, self.buffer = self.buffer, ''
        if self.inside and self.spoken:  # reply cut before the closing tag: the beginning is still useful
            self.found.append(rest)
            return ''
        return rest

    def notes(self):
        result = []
        for text in self.found[:self.count]:
            text = ' '.join(text.replace('[', '(').replace(']', ')').replace('<', '').replace('>', '').split())
            if len(text) > NOTE_CHARS:
                text = text[:NOTE_CHARS].rsplit(' ', 1)[0] + '…'
            if text:
                result.append(text)
        return result


def joined_notes(notes):
    return notes[0] if len(notes) == 1 else ' '.join(f'Picture {index}: {text}' for index, text in enumerate(notes, 1))


def history_mark(note=''):
    """What the history says in place of the picture."""
    return ('[IMG: The user sent an image; pixels are not included here.'
            + (' What you noted when you saw it: ' + note if note else '') + ']')


def normalized(image):
    from PIL import Image, ImageOps
    image = ImageOps.exif_transpose(image).convert('RGB')
    return image


def save(image, message_id, index=0):
    if not re.fullmatch(r'typed-[a-f0-9]{32}', message_id):
        raise ValueError('Invalid image identifier.')
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    purge()
    buffer = io.BytesIO()
    normalized(image).save(buffer, format='PNG')
    if buffer.tell() > MAX_BYTES:
        raise ValueError('Image too large: 8 MB at most after conversion.')
    if not 0 <= index < MAX_IMAGES:
        raise ValueError('Three images at most per message.')
    path = DIRECTORY / (message_id + '-' + str(index + 1) + '.png')
    path.write_bytes(buffer.getvalue())
    return str(path)


def purge(all_images=False):
    """Delete only app-owned screenshots, at 06:00 or actual chat-window closure."""
    from daily_cycle import start
    cutoff = start().timestamp()
    removed = set()
    for path in DIRECTORY.glob('typed-*.png'):
        if not re.fullmatch(r'typed-[a-f0-9]{32}(?:-[1-3])?\.png', path.name):
            continue
        if path.resolve().parent != DIRECTORY.resolve():
            continue
        if all_images or path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)
            removed.add(str(path))
    return removed


def validate(paths):
    if not isinstance(paths, list) or len(paths) > MAX_IMAGES:
        raise ValueError('Three images at most per message.')
    result = []
    for value in paths:
        if not isinstance(value, str):
            raise ValueError('Invalid image path.')
        path = Path(value).resolve()
        if path.parent != DIRECTORY.resolve() or not re.fullmatch(r'typed-[a-f0-9]{32}(?:-[1-3])?\.png', path.name):
            raise ValueError('The image must come from Mio’s chat box.')
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            raise ValueError('Image missing or larger than 8 MB.')
        from PIL import Image
        with Image.open(path) as image:
            if image.format != 'PNG':
                raise ValueError('Image format not accepted: PNG expected.')
            image.verify()
        result.append(str(path))
    return result


def require_model(config):
    """Accept any vision model loaded in LM Studio and set the image tokens of its architecture."""
    global IMAGE_TOKENS
    if config.get('engine') != 'lmstudio':
        raise ValueError('Images currently need a vision model loaded in LM Studio.')
    from local_engine import request
    url = urlsplit(config['url'])
    rows = request(url.scheme + '://' + url.netloc + '/api/v1/models')['models']
    model = next((row for row in rows if any(instance['id'] == config['model']
                 for instance in row.get('loaded_instances', []))), None)
    if not model or not model.get('capabilities', {}).get('vision'):
        raise ValueError('The loaded model has no vision. Load a vision model with its projector (mmproj) file.')
    IMAGE_TOKENS = VIEW_TOKENS.get(model.get('architecture'), DEFAULT_VIEW_TOKENS)


def attach(messages, paths):
    paths = validate(paths)
    result = [dict(row) for row in messages]
    index = next(i for i in range(len(result)-1, -1, -1) if result[i]['role'] == 'user')
    content = [{'type': 'text', 'text': result[index]['content']}]
    for path in paths:
        content.append({'type': 'image_url', 'image_url': {
            'url': 'data:image/png;base64,' + base64.b64encode(Path(path).read_bytes()).decode('ascii')}})
    result[index]['content'] = content
    return result


def prepare(messages, paths, available):
    """One overview plus a complete grid, divided equally among originals.

    Square encoder inputs avoid backend-dependent automatic panoramic crops.
    Never upscale source pixels or alter saved originals/history.
    """
    from PIL import Image
    from context_budget import estimate, ContextLimitExceeded
    paths = validate(paths)
    share = available // len(paths)
    result = [dict(row) for row in messages]
    index = next(i for i in range(len(result)-1, -1, -1) if result[i]['role'] == 'user')
    content = [{'type': 'text', 'text': result[index]['content']}]
    used = 0
    for number, path in enumerate(paths, 1):
        with Image.open(path) as source:
            source = source.convert('RGB')
            width, height = source.size
            # Include visual delimiters and spatial labels in the allocation.
            max_views = share // (IMAGE_TOKENS + 80)
            if max_views < 1:
                raise ContextLimitExceeded('Not enough room left for the images; the final margin is kept.')
            cols, rows = 1, 1
            best = max(width, height)
            for x in range(1, min(math.ceil(width / MAX_SIDE), max_views) + 1):
                for y in range(1, min(math.ceil(height / MAX_SIDE), max_views // x) + 1):
                    if x*y < 2 or 1 + x*y > max_views:
                        continue
                    size = max(width / x, height / y)
                    if size < best:
                        cols, rows, best = x, y, size
            views = [('whole picture', source)]
            if cols * rows > 1:
                for y in range(rows):
                    for x in range(cols):
                        views.append((f'detail row {y+1}/{rows}, column {x+1}/{cols}',
                                      source.crop((x*width//cols, y*height//rows,
                                                   (x+1)*width//cols, (y+1)*height//rows))))
            for label, view in views:
                caption = f'Photo {number}/{len(paths)} — {label}.'
                used += IMAGE_TOKENS + 8 + estimate(caption)
                content.append({'type': 'text', 'text': caption})
                view = view.copy()
                view.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
                square = Image.new('RGB', (MAX_SIDE, MAX_SIDE), 'white')
                square.paste(view, ((MAX_SIDE-view.width)//2, (MAX_SIDE-view.height)//2))
                buffer = io.BytesIO()
                square.save(buffer, format='PNG')
                content.append({'type': 'image_url', 'image_url': {
                    'url': 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii')}})
            logging.info('Picture %s/%s: original %sx%s, grid %sx%s, %s views, budget %s.',
                         number, len(paths), width, height, cols, rows, len(views), share)
    if used > available:
        raise ContextLimitExceeded('The detailed views exceed the image budget; nothing was sent.')
    result[index]['content'] = content
    return result, used
