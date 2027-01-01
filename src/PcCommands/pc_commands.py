"""Simple PC commands said aloud, clicked in the chat panel or typed: our own code, no language model.

Only what is written in the list can happen. The list is settings/components/pc_commands.json, edited in the panel; Vosk
receives the sentences, Mio and the panel run the action. Nothing here deletes a file, runs a script or a free command:
an application is opened by the target the user chose, a window is asked to close normally and may offer to save.
Standard library only: Vosk, Mio and the interface each import this file with their own Python.
"""
import ctypes
import json
import os
import re
import struct
import time
import unicodedata
from ctypes import wintypes
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'settings/components/pc_commands.json'
DEFAULTS = {'en': ROOT / 'settings/defaults/settings/components/pc_commands.json',  # one original list per command language
            'fr': ROOT / 'settings/defaults/settings/components/pc_commands.fr.json'}


def language():
    """Language of the commands: the one of the interface, whose Vosk model is in use."""
    try:
        chosen = json.loads((ROOT / 'settings/components/language.json').read_text(encoding='utf-8-sig'))['interface_language']
    except (OSError, ValueError, KeyError, TypeError):
        return 'en'
    return chosen if chosen in DEFAULTS else 'en'


def original(code=None):
    """The original list of this language."""
    return json.loads(DEFAULTS[code or language()].read_text(encoding='utf-8-sig'))


LANGUAGE = language()  # read once: Mio, Vosk and the window start again, or call follow_language, after a change
GROUPS = ('Mio', 'Message box', 'YouTube', 'Google', 'Claude', 'Web page', 'Tabs', 'Applications', 'Windows', 'Sound', 'Sound output', 'Music', 'Folders', 'Screenshots', 'This panel')
# action: (group, what it does, word to replace in the sentence)
ACTIONS = {
    'mio.start': ('Mio', 'Turns Mio on. You can say it as soon as this window is open', None),
    'mio.stop': ('Mio', 'Turns Mio off completely and closes this window. You confirm first', None),
    'app.open_on': ('Applications', 'Opens a program full size on the screen you choose. If it is already open, this opens a second window', 'app_screen'),
    'app.close_on': ('Applications', 'Closes a program on the screen you choose. It may ask you to save your work', 'app_screen'),
    'claude.write': ('Claude', 'Writes a message to Claude: its window comes in front, then you say your sentence', 'text'),
    'claude.clear': ('Claude', 'Erases what is written in the message box of Claude, to start again', None),
    'claude.send': ('Claude', 'Sends Claude the message you have just dictated', None),
    'claude.stop': ('Claude', 'Stops Claude in the middle of its answer, as a click on its square button', None),
    'claude.focus': ('Claude', 'If Claude is open several times: chooses the one you will write in', 'screen'),
    'claude.open_on': ('Claude', 'Opens Claude full size on the screen you choose. If it is already open, its window goes there', 'screen'),
    'claude.close_on': ('Claude', 'Closes Claude on the screen you choose', 'screen'),
    'claude.front': ('Claude', 'Shows Claude again when another window hides it', None),
    'claude.select': ('Claude', 'If Claude is open several times: goes to the one on the screen you choose', 'screen'),
    'claude.screen': ('Claude', 'Sends Claude to the screen you choose, full size', 'screen'),
    'claude.move': ('Claude', 'Moves Claude from one screen to another: say the screen where it is, then the one where you want it', 'screen_move'),
    'claude.minimize': ('Claude', 'Hides Claude without closing it. You find it again in the bar at the bottom of the screen', None),
    'claude.maximize': ('Claude', 'Shows Claude on the whole screen', None),
    'claude.left': ('Claude', 'Puts Claude on the left half of the screen, to keep room for another window', None),
    'claude.right': ('Claude', 'Puts Claude on the right half of the screen, to keep room for another window', None),
    'chat.focus': ('Applications', 'If this chat application is open several times: chooses the one you will write in', 'app_screen'),
    'chat.write': ('Applications', 'Writes a message in another chat application, such as ChatGPT: say the command, then your sentence', 'app_text'),
    'chat.send': ('Applications', 'Sends the message you have just dictated in this chat application', 'app'),
    'app.front': ('Windows', 'Shows a program again when another window hides it', 'app'),
    'app.select': ('Windows', 'Goes to a program on the screen you choose, as if you clicked in it. What you say next is done there', 'app_screen'),
    'app.minimize': ('Windows', 'Hides a program without closing it. You find it again in the bar at the bottom of the screen', 'app'),
    'app.maximize': ('Windows', 'Shows a program on the whole screen', 'app'),
    'app.left': ('Windows', 'Puts a program on the left half of the screen, to see two windows side by side', 'app'),
    'app.right': ('Windows', 'Puts a program on the right half of the screen, to see two windows side by side', 'app'),
    'app.screen': ('Windows', 'Sends a program to the screen you choose, full size', 'app_screen'),
    'app.move': ('Windows', 'Moves a program from one screen to another: say the screen where it is, then the one where you want it', 'app_move'),
    'volume.set': ('Sound', 'Sets the volume of the whole PC', 'number'),
    'volume.up': ('Sound', 'Turns the whole PC up a little (10 more)', None),
    'volume.down': ('Sound', 'Turns the whole PC down a little (10 less)', None),
    'volume.off': ('Sound', 'Cuts all the sound of the PC. You no longer hear Mio either', None),
    'volume.on': ('Sound', 'Puts the sound of the PC back after cutting it', None),
    'voice.set': ('Sound', 'Sets only the voice of Mio, without changing the music or the games', 'number'),
    'confirm.yes': ('Sound', 'Answers yes when Mio asks you to confirm, for example before a very loud volume', None),
    'confirm.no': ('Sound', 'Answers no when Mio asks you to confirm: nothing is done', None),
    'output.use': ('Sound output', 'Sends the sound to this device, for example headphones or speakers. ● is the one in use', 'output'),
    'video.select': ('Music', 'If several videos or songs are open: chooses the one that the commands of this section control', 'screen'),
    'video.volume': ('Music', 'Sets the sound of the video only, without changing the rest of the PC', 'level'),
    'video.up': ('Music', 'Turns the video up a little (10 more)', None),
    'video.down': ('Music', 'Turns the video down a little (10 less)', None),
    'video.mute': ('Music', 'Cuts the sound of the video only, to talk quietly with Mio', None),
    'video.sound': ('Music', 'Puts the sound of the video back', None),
    'video.escape': ('Music', 'Leaves full screen. It is the Escape key of the keyboard: it also closes a menu or a small window', None),
    'media.pause': ('Music', 'Pauses the music or the video', None),
    'media.play': ('Music', 'Starts the music or the video again after a pause', None),
    'media.next': ('Music', 'Goes to the next song or video', None),
    'media.previous': ('Music', 'Goes back to the previous song or video', None),
    'youtube.open': ('YouTube', 'Opens YouTube, or goes back to it if it is already open', None),
    'youtube.new': ('YouTube', 'Opens a second YouTube on the screen you choose; the first one stays open', 'screen'),
    'youtube.search': ('YouTube', 'Looks for videos on YouTube', 'text'),
    'youtube.video': ('YouTube', 'Starts a video or opens a channel you see on the page: say two or three words of its title', 'text'),
    'youtube.playlist': ('YouTube', 'Shows the list of the next videos, when it is hidden beside the video', None),
    'youtube.skip': ('YouTube', 'Skips the ad, as soon as YouTube shows its “Skip” button', None),
    'web.back': ('Web page', 'Goes back to the page you were looking at before', None),
    'web.forward': ('Web page', 'Shows the rest of a list of results, or the page you have just left', None),
    'youtube.full': ('YouTube', 'Shows the YouTube video on the whole screen', None),
    'youtube.close': ('YouTube', 'Closes YouTube on the screen you choose; your other tabs stay open', 'screen'),
    'google.search': ('Google', 'Looks for something on Google', 'text'),
    'google.ai': ('Google', 'Shows the answer written by Google’s artificial intelligence', None),
    'google.all': ('Google', 'Goes back to all the results of your search', None),
    'google.images': ('Google', 'Shows only the pictures found for your search', None),
    'google.videos': ('Google', 'Shows only the videos found for your search', None),
    'google.news': ('Google', 'Shows only the news about your search', None),
    'google.shorts': ('Google', 'Shows only the short videos found for your search', None),
    'google.web': ('Google', 'Shows only the links to sites, without pictures or videos', None),
    'google.products': ('Google', 'Shows the products to buy found for your search', None),
    'web.number': ('Web page', 'Goes straight to one page of a long list, like the numbers at the bottom of the results', 'number'),
    'link.chrome': ('Web page', 'Clicks a link you see in Chrome: say two or three of its words', 'text'),
    'link.firefox': ('Web page', 'Clicks a link you see in Firefox: say two or three of its words', 'text'),
    'favorite.open': ('Web page', 'Opens a site kept in your favorites bar: say its name', 'text'),
    'vpn.on': ('Web page', 'Hides your internet address from the sites, with the VPN of Firefox', None),
    'page.down': ('Web page', 'Goes down in the page, to read what follows', None),
    'page.up': ('Web page', 'Goes back up in the page', None),
    'page.top': ('Web page', 'Goes straight back to the top of the page', None),
    'text.write': ('Message box', 'Writes your message to Mio for you: say the command, then your sentence', 'text'),
    'text.clear': ('Message box', 'Erases the text of your message to start again; your pictures stay', None),
    'text.send': ('Message box', 'Sends your message to Mio, with its pictures', None),
    'tab.new': ('Tabs', 'Opens a new tab', None),
    'tab.show': ('Tabs', 'Goes to one of your open tabs: the first one on the left is number one', 'tab'),
    'tab.close': ('Tabs', 'Closes one of your open tabs: the first one on the left is number one', 'tab'),
    'tab.new_on': ('Tabs', 'If you have a browser on several screens: opens a new tab on the one you choose', 'screen'),
    'tab.show_on': ('Tabs', 'If you have a browser on several screens: goes to a tab of the one you choose', 'tab_screen'),
    'tab.close_on': ('Tabs', 'If you have a browser on several screens: closes a tab of the one you choose', 'tab_screen'),
    'folder.open': ('Folders', 'Opens one of your folders', 'folder'),
    'screen.shot': ('Screenshots', 'Takes a picture of this screen and adds it to your message, to show it to Mio', 'screen'),
    'screen.remove': ('Screenshots', 'Removes a picture from your message: the first one is number one', 'place'),
    'panel.open': ('This panel', 'Opens this list of commands', None),
    'panel.favorites': ('This panel', 'Shows only your favorite commands, those with a star', None),
    'panel.close': ('This panel', 'Closes this list of commands', None),
    'panel.up': ('This panel', 'Goes back up in this list', None),
    'panel.down': ('This panel', 'Goes down in this list', None),
    'panel.group': ('This panel', 'Goes straight to a section of this list: say its yellow title', 'group'),
}

# Said under the title of each section: what it is for, then what it needs on the computer.
ABOUT = {
    'Mio': 'To turn Mio on and off with your voice.',
    'Message box': 'To dictate a message to Mio instead of typing it.',
    'YouTube': 'To find and watch YouTube videos without the mouse.',
    'Google': 'To search on Google and choose the kind of results: pictures, videos, news…',
    'Claude': 'Claude is another artificial intelligence, in its own application. Here you write to it with your voice, you stop it, and you move its window.',
    'Web page': 'To read a site without the mouse: open a link, go down, go back.',
    'Tabs': 'A tab is a page open at the top of your browser. Here you open some, go from one to another, or close them.',
    'Applications': 'To open and close your programs, and write in your other chat applications.',
    'Windows': 'To arrange your programs: in front, on one side, on another screen. To see the number of a screen: Windows Settings, Display, “Identify”.',
    'Sound': 'To set the volume of the PC and the one of Mio’s voice.',
    'Sound output': 'To choose where the sound comes out: headphones, speakers, screen…',
    'Music': 'To control the music or the video being played, without leaving what you are doing.',
    'Folders': 'To open your folders. Add any of yours with “Edit”.',
    'Screenshots': 'To show Mio what is on your screen.',
    'This panel': 'To use this list with your voice.',
}
BROWSER_NEEDED = 'These commands only work if Chrome or Firefox is installed on your PC.'
APPLICATION_NEEDED = 'These commands only work if the application is installed on your PC. Add any of yours with “Edit”.'
NEEDED = {'Claude': 'These commands only work if the Claude application is installed on your PC.',
          'YouTube': BROWSER_NEEDED, 'Google': BROWSER_NEEDED, 'Web page': BROWSER_NEEDED, 'Tabs': BROWSER_NEEDED,
          'Applications': APPLICATION_NEEDED, 'Windows': APPLICATION_NEEDED}
# Free words of the example shown with a command.
SAMPLES = {
    'text.write': 'hello Mio, how are you',
    'youtube.search': 'funny cats',
    'youtube.video': 'funny cats',
    'google.search': 'chocolate cake recipe',
    'claude.write': 'explain this text to me',
    'chat.write': 'give me an idea for dinner',
    'link.chrome': 'read more',
    'link.firefox': 'read more',
    'favorite.open': 'wikipedia',
}
PANEL_OPEN = False  # set by the window: the titles of the list are commands only while it is open
CONFIRMING = False  # set by Mio: « oui », « non »... are commands only while a question (loud volume, shutdown) waits for them; the window sets its own
LOUD = 85  # a volume above it is asked again: a recognition mistake must not blow the ears


def _english(n):
    """0 to 100 in English words, as Vosk writes them."""
    small = ('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen '
             'eighteen nineteen').split()
    if n < 20:
        return small[n]
    if n == 100:
        return 'one hundred'
    ten, rest = divmod(n, 10)
    return 'twenty thirty forty fifty sixty seventy eighty ninety'.split()[ten - 2] + (' ' + small[rest] if rest else '')


def _french(n):
    """0 to 100 in French words, as Vosk writes them."""
    small = ('zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize').split()
    tens = {20: 'vingt', 30: 'trente', 40: 'quarante', 50: 'cinquante', 60: 'soixante', 80: 'quatre vingt'}
    if n < 17:
        return small[n]
    if n < 20:
        return 'dix ' + small[n - 10]
    if n == 100:
        return 'cent'
    base = next(t for t in (80, 60, 50, 40, 30, 20) if n >= t)
    rest = n - base
    link = ' et ' if rest in (1, 11) and base != 80 else ' '
    return tens[base] + (link + _french(rest) if rest else '')


NUMBERS = {n: (_french if LANGUAGE == 'fr' else _english)(n) for n in range(101)}
COLD = ('mio.start', 'mio.stop', 'confirm.')  # the only ones heard before Mio is started, when voices cannot be recognized yet
STEP = 10  # louder / quieter
TABS = 10  # tabs of Chrome, from left to right
PLACES = 3  # pictures in one message
OUTPUT = {'en': 'output ', 'fr': 'sortie '}  # “output two”, until the user renames it


def follow_language():
    """The language of the interface has just been changed in this program."""
    global LANGUAGE
    LANGUAGE = language()
    NUMBERS.update({n: (_french if LANGUAGE == 'fr' else _english)(n) for n in range(101)})


PROGRAMS = ('.exe', '.lnk')
STORE_APP = 'shell:appsfolder\\'  # an application of the Start menu (Store), « shell:AppsFolder\Claude_…!Claude »


def normalize(text):
    """Same comparison as Vosk: no accent, no capital, no punctuation."""
    folded = unicodedata.normalize('NFKD', str(text).casefold())
    return re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in folded if not unicodedata.combining(c))).strip()


_E = '(?:e|er|ez|es|ee)'
VERBS = re.compile(r'^(?:(ferm|cherch|recherch|effac|ignor|coup|affich|pass)' + _E + r'|(ouvr)(?:e|ir|ez|es|ie)|(redui)(?:s|t|re|sez)|(agrandi)(?:s|t|r|ssez))$')


def fold(text):
    """« ferme », « fermer », « fermez » sound the same: one form for all, and no plural."""
    def one(word):
        verb = VERBS.match(word)
        return next(filter(None, verb.groups())) if verb else word[:-1] if len(word) > 3 and word.endswith('s') else word
    return ' '.join(one(word) for word in normalize(text).split())


def _any_form(word):
    """Key word of a free sentence, as a pattern: « ouvre » is also written « ouvrez », « ouvrir »."""
    verb = VERBS.match(normalize(word))
    if verb:
        return next(filter(None, verb.groups())) + r'\w*'
    return re.escape(word)


def spoken(text):
    """As Vosk must hear it: accents are kept, its dictionary needs them."""
    return re.sub(r"[^\w']+", ' ', unicodedata.normalize('NFC', str(text).casefold())).strip()


class SaidTwice(ValueError):
    """The same sentence for two commands. uses: (id, name, what it does) of both; the id is '' for a sentence of Mio."""

    def __init__(self, phrase, first, second):
        super().__init__(f'“{phrase}” is already used for: {first[2]}.')
        self.phrase, self.uses = phrase, (first, second)


def validate(value, reserved=()):
    """reserved: sentences already used by Mio (Stop, wake...), given when the user saves the list."""
    if not isinstance(value, dict) or type(value.get('enabled')) is not bool:
        raise ValueError('Commands: “enabled” must be true or false.')
    if any(i.get('name') not in GROUPS for i in value.get('groups', []) if isinstance(i, dict)):
        raise ValueError('Titles of this list: unknown title.')
    for key in ('apps', 'folders', 'outputs', 'groups'):
        items = value.get(key, [])
        if not isinstance(items, list) or any(not isinstance(i, dict) or not all(isinstance(i.get(k), str) and i[k].strip() for k in ('name', 'target', 'spoken')) for i in items):
            raise ValueError('Applications and folders: each one needs a name, a file and the words to say.')
        if key in ('outputs', 'groups'):
            continue  # two screens of the same model have the same name
        names = [i['name'].casefold() for i in items]
        if len(set(names)) != len(names):
            raise ValueError('Two applications or two folders have the same name.')
    for item in value['apps']:
        if not item['target'].casefold().endswith(PROGRAMS) and not item['target'].casefold().startswith(STORE_APP):
            raise ValueError(item['name'] + ': choose a program (.exe), a shortcut (.lnk) or an application of the Start menu (shell:AppsFolder\\…).')
    if not isinstance(value.get('favorites', []), list) or type(value.get('reduced', False)) is not bool:
        raise ValueError('Commands: damaged favorites.')
    sentences = value.get('sentences')
    if not isinstance(sentences, dict) or set(sentences) != set(ACTIONS):
        raise ValueError('Commands: the list of sentences is incomplete.')
    for action, phrases in sentences.items():
        word = ACTIONS[action][2]
        if not isinstance(phrases, list) or any(not isinstance(p, str) or not p.strip() for p in phrases):
            raise ValueError(ACTIONS[action][1] + ': write at least one word per sentence.')
        for phrase in phrases:
            needed = {'app_screen': ('app', 'screen'), 'tab_screen': ('tab', 'screen'), 'app_move': ('app', 'screen', 'to'), 'app_text': ('app', 'text'), 'screen_move': ('screen', 'to')}.get(word, (word,) if word else ())
            if any(phrase.count('{' + one + '}') != 1 for one in needed) or '{' in re.sub(r'\{(?:' + '|'.join(needed or ('-',)) + r')\}', '', phrase):
                raise ValueError(f'“{phrase}”: ' + ('write ' + ' and '.join('{' + one + '}' for one in needed) + ' once.' if needed else 'no { } here.'))
    used = {normalize(phrase): ('', '', 'Mio') for phrase in reserved}
    every = rows(value)
    for row in every:
        if waits_for_words(row['id']):
            continue  # its key words never refuse a list: any other command with the same words comes first
        for phrase in row['phrases']:
            key = normalize(phrase)
            if len(key.split()) < 2 and len(key) < 3 and not row['id'].startswith('confirm.'):  # “ok” only answers a question
                raise ValueError(f'“{phrase}”: two words, or one word of three letters at least.')
            if key in used:
                raise SaidTwice(phrase, used[key], (row['id'], row['name'], row['does']))
            used[key] = row['id'], row['name'], row['does']
    for row in every if reserved else ():  # the user is told when saving; a title of the list may bear the same words
        if not waits_for_words(row['id']):
            continue
        # its key words, said alone; then its whole sentence, with « … » in place of the free words
        for phrase, key in [(phrase, normalize(phrase)) for phrase in row['phrases']] + [(shown, shown.casefold()) for shown in row['shown']]:
            other = used.setdefault(key, (row['id'], row['name'], row['does']))
            if other[0] != row['id'] and not other[0].startswith('panel.group:'):
                raise SaidTwice(phrase, other, (row['id'], row['name'], row['does']))
    return value


def translated(value):
    """A list saved in another language: what the user never changed takes the original words of the present one."""
    saved = value.get('language', LANGUAGE)
    if saved == LANGUAGE or saved not in DEFAULTS:
        return value
    before, now = original(saved), original(LANGUAGE)
    value['sentences'] = {action: now['sentences'].get(action, said) if said == before['sentences'].get(action) else said
                          for action, said in value['sentences'].items()}
    for key in ('apps', 'folders', 'groups'):
        old, new = ({item['target']: item['spoken'] for item in one[key]} for one in (before, now))
        for item in value.get(key, []):
            if item['spoken'] == old.get(item['target']):
                item['spoken'] = new.get(item['target'], item['spoken'])
    return value


def add_new(value, first):
    """Commands added by an update. A sentence the user already says for something else stays theirs: the new one is left out."""
    known = value['sentences']
    empty = dict.fromkeys(ACTIONS, [])
    value['sentences'] = {action: known.get(action, []) for action in ACTIONS}
    used = {normalize(phrase) for row in rows(value) if not waits_for_words(row['id']) and not of_claude(row) for phrase in row['phrases']}
    for action in ACTIONS:
        if action not in known:
            for template in first[action]:
                said = {normalize(phrase) for row in rows({**value, 'sentences': {**empty, action: [template]}}) if not waits_for_words(row['id']) for phrase in row['phrases']}
                if not said & used:
                    value['sentences'][action] = value['sentences'][action] + [template]
                    used |= said


def load():
    """The user's list; a damaged or missing one gives back the original list."""
    first = original(LANGUAGE)
    for path in (CONFIG, DEFAULTS[LANGUAGE]):
        try:
            value = translated(json.loads(path.read_text(encoding='utf-8-sig')))
            add_new(value, first['sentences'])
            titles = value.setdefault('groups', [])
            said = {normalize(phrase) for phrases in value['sentences'].values() for phrase in phrases} | {normalize(one['spoken']) for one in titles}
            for one in first['groups']:  # titles added by an update, never against a word already used
                if one['name'] not in {title['name'] for title in titles} and normalize(one['spoken']) not in said:
                    titles.append(one)
            titles.sort(key=lambda title: GROUPS.index(title['name']) if title['name'] in GROUPS else 0)
            value['language'] = LANGUAGE
            return validate(value)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    raise ValueError('pc_commands.json: no usable list.')


def screens():
    """Screens plugged in now: [(number given by Windows, (left, top, right, bottom) in real pixels)]."""
    class Monitor(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('whole', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD), ('device', wintypes.WCHAR * 32)]
    user, found = ctypes.WinDLL('user32'), []
    user.SetThreadDpiAwarenessContext.restype, user.SetThreadDpiAwarenessContext.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    user.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

    @ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.LPARAM)
    def visit(handle, _dc, _rect, _):
        one = Monitor(size=ctypes.sizeof(Monitor))
        number = re.search(r'(\d+)$', one.device) if user.GetMonitorInfoW(handle, ctypes.byref(one)) else None
        if number:
            found.append((int(number[1]), (one.whole.left, one.whole.top, one.whole.right, one.whole.bottom)))
        return True
    before = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    try:
        user.EnumDisplayMonitors(None, None, visit, 0)
    finally:
        user.SetThreadDpiAwarenessContext(before)
    return sorted(found)


def screen_names():
    """{number given by Windows: name of the monitor}, e.g. “Dell U2720Q”."""
    user, paths, modes, names = ctypes.WinDLL('user32'), ctypes.c_uint32(), ctypes.c_uint32(), {}
    if user.GetDisplayConfigBufferSizes(2, ctypes.byref(paths), ctypes.byref(modes)):
        return names
    links, ignored = ctypes.create_string_buffer(72 * paths.value), ctypes.create_string_buffer(64 * modes.value)
    if user.QueryDisplayConfig(2, ctypes.byref(paths), links, ctypes.byref(modes), ignored, None):
        return names

    def ask(kind, size, end, start, stop):
        """Text of an answer of Windows about one end (graphics card output or monitor) of a link."""
        answer = ctypes.create_string_buffer(struct.pack('<II12s', kind, size, end), size)
        return '' if user.DisplayConfigGetDeviceInfo(answer) else answer.raw[start:stop].decode('utf-16-le', 'ignore').split('\0')[0]
    for index in range(paths.value):
        link = links.raw[index * 72:index * 72 + 72]
        number, name = re.search(r'(\d+)$', ask(1, 84, link[:12], 20, 84)), ask(2, 420, link[20:32], 36, 164).strip()
        if number and name:
            names.setdefault(int(number[1]), name)
    return names


def with_devices(config):
    """The sound outputs and screens plugged in now, each output with the words chosen for it, or « sortie deux »."""
    chosen = {item['target']: item for item in config.get('outputs', [])}
    taken = {normalize(item['spoken']) for item in chosen.values()}
    free = [words for words in (OUTPUT[LANGUAGE] + NUMBERS[n] for n in range(1, 10)) if normalize(words) not in taken]
    try:
        plugged = outputs()
    except OSError:
        plugged = []
    found = []
    for identifier, name, _default in plugged:
        words = chosen[identifier]['spoken'] if identifier in chosen else free.pop(0) if free else spoken(name)
        found.append({'name': name.split(' (')[0], 'target': identifier, 'spoken': words})
    names = screen_names()
    shown = [{'name': names.get(number) or f'{right - left} × {bottom - top}', 'target': str(number), 'spoken': NUMBERS[number]}
             for number, (left, top, right, bottom) in screens() if number in NUMBERS]
    places = [{'name': str(n), 'target': str(n), 'spoken': NUMBERS[n]} for n in range(1, PLACES + 1)]
    return {**config, 'outputs': found, 'screens': shown, 'places': places,
            'levels': [{'name': str(n), 'target': str(n), 'spoken': NUMBERS[n]} for n in range(0, 101, 10)],
            'tabs': [{'name': str(n), 'target': str(n), 'spoken': NUMBERS[n]} for n in range(1, TABS + 1)]}


def waits_for_words(identifier):
    return ACTIONS[identifier.partition(':')[0]][2] in ('text', 'app_text')


def opening_words(templates):
    """« zone de texte », « recherche youtube »: said alone, the command opens and waits for the words. One word is not enough:
    « youtube » or « vidéo » alone is too often heard in a noise."""
    keys = [spoken(t.split('{text}')[0]) for t in templates if not spoken(t.split('{text}')[1])]
    return dict.fromkeys(key for key in keys if len(key.split()) > 1)


CLAUDE = {'name': 'Claude', 'target': 'shell:AppsFolder\\Claude_pzs8sxrjxfjjc!Claude', 'spoken': 'claude'}  # its section works even when it is not in the list


def of_claude(row):
    """Command of any application, here for Claude."""
    return row['id'].startswith('app.') and normalize(row['id'].split(':')[1]) == 'claude'


def rows(given):
    """One row per thing that can be done: id, group, does, name, shown sentences, {sentence: argument}."""
    result = []
    for action, (group, does, word) in ACTIONS.items():
        # Claude has its own section, and its own commands there.
        config = dict(given, apps=[item for item in given.get('apps', []) if normalize(item['name']) != 'claude']) if action.startswith('chat.') else given
        templates = config['sentences'][action]
        if not templates:
            continue
        if word == 'app_screen':  # two words: the program, then the screen
            for item in config.get('apps', []):
                for screen in config.get('screens', []):
                    phrases = [spoken(t.replace('{app}', ' ' + item['spoken'] + ' ').replace('{screen}', ' ' + screen['spoken'] + ' ')) for t in templates]
                    result.append({'id': f"{action}:{item['name']}:{screen['target']}", 'group': group, 'does': does,
                                   'name': item['name'] + ' → ' + screen['name'], 'shown': phrases, 'phrases': dict.fromkeys(phrases)})
        elif word == 'app_move':  # three words: the program, the screen where its window is, the screen where it goes
            for item in config.get('apps', []):
                for start in config.get('screens', []):
                    for end in config.get('screens', []):
                        if start['target'] == end['target']:
                            continue
                        phrases = [spoken(t.replace('{app}', ' ' + item['spoken'] + ' ').replace('{screen}', ' ' + start['spoken'] + ' ').replace('{to}', ' ' + end['spoken'] + ' ')) for t in templates]
                        result.append({'id': f"{action}:{item['name']}:{start['target']}:{end['target']}", 'group': group, 'does': does,
                                       'name': item['name'] + ' ' + start['name'] + ' → ' + end['name'], 'shown': phrases, 'phrases': dict.fromkeys(phrases)})
        elif word == 'screen_move':  # the screen where the window is, the screen where it goes
            for start in config.get('screens', []):
                for end in config.get('screens', []):
                    if start['target'] != end['target']:
                        phrases = [spoken(t.replace('{screen}', ' ' + start['spoken'] + ' ').replace('{to}', ' ' + end['spoken'] + ' ')) for t in templates]
                        result.append({'id': f"{action}:{start['target']}:{end['target']}", 'group': group, 'does': does,
                                       'name': start['name'] + ' → ' + end['name'], 'shown': phrases, 'phrases': dict.fromkeys(phrases)})
        elif word == 'tab_screen':  # two words: the tab, then the screen of its browser
            for tab in config.get('tabs', []):
                for screen in config.get('screens', []):
                    phrases = [spoken(t.replace('{tab}', ' ' + tab['spoken'] + ' ').replace('{screen}', ' ' + screen['spoken'] + ' ')) for t in templates]
                    result.append({'id': f"{action}:{tab['name']}:{screen['target']}", 'group': group, 'does': does,
                                   'name': tab['name'] + ' → ' + screen['name'], 'shown': phrases, 'phrases': dict.fromkeys(phrases)})
        elif word in ('app', 'folder', 'output', 'screen', 'place', 'tab', 'level', 'group'):
            for item in config.get(word + 's', []):
                said = item['spoken'].split('/') if word == 'group' else [item['spoken']]  # a title said two ways: « musique / vidéo »
                phrases = [spoken(t.replace('{' + word + '}', ' ' + one + ' ')) for t in templates for one in said if one.strip()]
                result.append({'id': action + ':' + item['target' if word in ('output', 'screen') else 'name'], 'group': group, 'does': does, 'name': item['name'], 'shown': phrases, 'phrases': dict.fromkeys(phrases)})
        elif word == 'number':
            phrases = {spoken(t.replace('{number}', ' ' + said + ' ')): number for t in templates for number, said in NUMBERS.items()}
            shown = [spoken(t.replace('{number}', ' ' + NUMBERS[30] + ' ')) for t in templates]
            if action == 'web.number':  # “page thirty” meant nothing
                shown = [' '.join(t.replace('{number}', '(numéro de page)' if LANGUAGE == 'fr' else '(page number)').split()) for t in templates]
            result.append({'id': action, 'group': group, 'does': does, 'name': '', 'shown': shown, 'phrases': phrases})
        elif word == 'app_text':  # the program, then free words: heard by the speech-to-text, not by Vosk
            for item in config.get('apps', []):
                result.append({'id': f"{action}:{item['name']}", 'group': group, 'does': does, 'name': item['name'],
                               'phrases': opening_words([t.replace('{app}', ' ' + item['spoken'] + ' ') for t in templates]),
                               'shown': [' … '.join(spoken(part) for part in t.replace('{app}', ' ' + item['spoken'] + ' ').split('{text}')).strip() for t in templates]})
        elif word == 'text':  # free words: heard by the speech-to-text; Vosk only hears the key words, said alone
            result.append({'id': action, 'group': group, 'does': does, 'name': '', 'shown': [' … '.join(spoken(part) for part in t.split('{text}')).strip() for t in templates], 'phrases': opening_words(templates)})
        else:
            phrases = [spoken(t) for t in templates]
            result.append({'id': action, 'group': group, 'does': does, 'name': '', 'shown': phrases, 'phrases': dict.fromkeys(phrases)})
    own = {normalize(phrase) for row in result if row['id'].startswith('claude.') for phrase in row['phrases']}
    for row in result:  # « claude gauche » belongs to the section of Claude; « réduis claude » still works
        if of_claude(row):
            row['phrases'] = {phrase: argument for phrase, argument in row['phrases'].items() if normalize(phrase) not in own}
    result.sort(key=lambda row: GROUPS.index(row['group']))
    return result


class Commands:
    """The list in use: sentence -> action."""

    def __init__(self, config=None):
        self.config = with_devices(load() if config is None else validate(config))
        self.rows = rows(self.config)
        self.sentences = {normalize(p): (row['id'], argument) for row in self.rows if not waits_for_words(row['id']) for p, argument in row['phrases'].items()}
        self.keys = {}  # command waiting for words -> its key words
        for row in self.rows:
            for key in row['phrases'] if waits_for_words(row['id']) else ():
                if self.sentences.get(normalize(key), ('panel.group:',))[0].startswith('panel.group:'):  # stronger than a title of the list
                    self.sentences[normalize(key)] = (row['id'], None)
                    self.keys.setdefault(row['id'], []).append(key)
        # Speech-to-text and the keyboard write numbers with digits.
        for action in ('volume.set', 'voice.set'):
            for template in self.config['sentences'][action]:
                self.sentences.update({normalize(template.replace('{number}', f' {n} ')): (action, n) for n in range(101)})
                self.sentences[normalize(template.replace('{number}', ' quatre-vingts ' if LANGUAGE == 'fr' else ' eighty '))] = (action, 80)

        self.folded = {}
        for sentence, found in self.sentences.items():
            self.folded.setdefault(fold(sentence), found)
        # The titles of the list: kept apart, they are commands only while the list is open.
        self.answers = {sentence: found for sentence, found in self.sentences.items() if found[0].startswith('confirm.')}
        self.folded_answers = {fold(sentence): found for sentence, found in self.answers.items()}
        self.sentences = {sentence: found for sentence, found in self.sentences.items() if sentence not in self.answers}
        self.folded = {sentence: found for sentence, found in self.folded.items() if not found[0].startswith('confirm.')}
        self.titles = {sentence: found for sentence, found in self.sentences.items() if found[0].startswith('panel.group:')}
        self.folded_titles = {fold(sentence): found for sentence, found in self.titles.items()}
        self.sentences = {sentence: found for sentence, found in self.sentences.items() if sentence not in self.titles}
        self.folded = {sentence: found for sentence, found in self.folded.items() if not found[0].startswith('panel.group:')}
        free = sorted([(template, action) for action, (_group, _does, word) in ACTIONS.items() if word == 'text'
                       for template in self.config['sentences'][action]]
                      + [(template.replace('{app}', item['spoken']), action + ':' + item['name']) for action, (_group, _does, word) in ACTIONS.items()
                         if word == 'app_text' for template in self.config['sentences'][action] for item in self.config['apps']],
                      key=lambda one: -len(one[0]))
        self.free = []
        # « google cherche », said before the words to search
        self.free_starts = [r'\W+'.join(_any_form(word) for word in template.split('{text}')[0].split()) for template, _action in free if template.split('{text}')[0].strip()]
        for template, action in free:
            # The speech-to-text may write a comma between the key words: « Google, recherche … ».
            before, after = (r'\W+'.join(_any_form(word) for word in part.split()) for part in template.split('{text}'))
            self.free.append((re.compile(r'(?:mio\W+)?' + (before + r'\b\W*' if before else '') + (r'(.+?)\s*\b' + after + r'\W*' if after else r'(.+)'), re.I | re.S), action))

    def key_words(self):
        """Fixed words of the free sentences: Vosk must know them to notice such a sentence."""
        return sorted({word for action, (_group, _does, kind) in ACTIONS.items() if kind in ('text', 'app_text')
                       for template in self.config['sentences'][action] for word in spoken(template.replace('{text}', ' ').replace('{app}', ' ')).split()})

    def screen_pieces(self):
        """Commands with a tab or screen number, given to Vosk in pieces (« ferme onglet », « deux », « écran »):
        it hears any number that way, and the code reads them. (whole sentences no longer given, pieces)"""
        kinds = ('app_screen', 'tab_screen', 'app_move', 'screen_move')
        actions = {action for action, (_group, _does, kind) in ACTIONS.items() if kind in kinds or kind == 'screen' and action != 'screen.shot'}
        whole, pieces = set(), set()
        for row in self.rows:
            if row['id'].partition(':')[0] in actions:
                whole.update(row['phrases'])
        for action in actions:
            for template in self.config['sentences'][action]:
                pieces.update(spoken(part) for part in re.split(r'\{\w+\}', template) if spoken(part) and '{text}' not in template)
        for kind in ('screens', 'tabs', 'apps'):
            pieces.update(spoken(item['spoken']) for item in self.config.get(kind, []))
        return whole, sorted(pieces)

    def for_vosk(self, cold=False):
        return [p for row in self.rows if not cold or row['id'].startswith(COLD) and row['id'] not in self.keys for p in row['phrases']] if self.config['enabled'] else []

    def match(self, text):
        """(id, argument) when the whole sentence is a command, else None."""
        known = self.sentences.get(normalize(text)) or self.sentences.get(self.in_words(text)) or self.folded.get(fold(self.in_words(text)))
        if not known and CONFIRMING:
            known = self.answers.get(normalize(text)) or self.folded_answers.get(fold(normalize(text)))
        if not known and PANEL_OPEN:
            known = self.titles.get(normalize(text)) or self.folded_titles.get(fold(normalize(text)))
        if known:
            return known
        for pattern, action in self.free:
            words = pattern.fullmatch(str(text).strip())
            if words and re.search(r'\w', words[1]):
                return action, words[1].strip()
        return None

    def waiting_first(self, action):
        """Sentences of a command, those that can wait for their words first: the list shows them."""
        keys = {key for name, said in self.keys.items() if name.partition(':')[0] == action for key in said}
        return sorted(self.config['sentences'][action], key=lambda t: spoken(t.split('{text}')[0]) not in keys)

    def application_of(self, identifier):
        """Application a command acts on, None for the other commands."""
        action, _, name = identifier.partition(':')
        browser = {'link.chrome': 'Chrome', 'link.firefox': 'Firefox'}.get(action)
        if browser:
            return {'name': browser, 'target': browser.lower() + '.exe', 'spoken': browser.lower()}
        if action.startswith('claude.'):
            return next((one for one in self.config['apps'] if normalize(one['name']) == 'claude'), CLAUDE)
        if not action.startswith(('app.', 'chat.')):
            return None
        return next((one for one in self.config['apps'] if (name + ':').startswith(one['name'] + ':')), None)

    def open_box(self, identifier):
        """« claude zone de texte », before its words: the cursor already waits in the message box of this program."""
        if identifier.partition(':')[0] not in ('chat.write', 'claude.write'):
            return True, ''
        item = self.application_of(identifier)
        try:
            missing = not_installed(item) if item else 'No longer in the list.'
            return (False, missing) if missing else chat('focus', item)
        except OSError as error:
            return False, str(error)

    def example(self, action, words=''):
        """A sentence ready to be said, with the names and numbers of this computer; without words, it stops at the key words."""
        template = self.waiting_first(action)[0]
        if not words:
            template = template.split('{text}')[0]

        def said(kind, index):
            items = self.config.get(kind, [])
            return items[index]['spoken'].split('/')[0] if index < len(items) else NUMBERS[index + 1]
        values = {'app': 'chatgpt' if action.startswith('chat.') else said('apps', 0), 'folder': said('folders', 0), 'screen': said('screens', 0 if '{to}' in template else 1),
                  'to': said('screens', 1), 'tab': said('tabs', 1), 'place': said('places', 0), 'level': NUMBERS[20], 'number': NUMBERS[3 if action == 'web.number' else 30],
                  'group': next((item['spoken'].split('/')[0] for item in self.config.get('groups', []) if item['name'] == 'YouTube'), ''), 'text': words}
        return ' '.join(re.sub(r'\{(\w+)\}', lambda hole: ' ' + values.get(hole[1], '') + ' ', template).split())

    def waits(self, action):
        return any(name.partition(':')[0] == action for name in self.keys)

    def words_after(self, text, action):
        """What is said after the key words of this command ('' when nothing yet); None when the sentence does not begin with them."""
        for key in self.keys.get(action, ()):
            start = re.match(r'\W*(?:mio\W+)?' + r'\W+'.join(_any_form(word) for word in key.split()) + r'\b\W*', str(text), re.I)
            if start:
                return str(text)[start.end():].strip()
        return None

    def dictation(self, text):
        """The same for « zone de texte » said in one breath with its words, unless it is another command (« zone texte clear »)."""
        found = self.match(text) if self.config['enabled'] else ('',)
        return self.words_after(text, 'text.write') if found is None or found[0] == 'text.write' else None

    def is_free(self, text):
        """Free words: only the speech-to-text can hear them, not Vosk."""
        found = self.match(text)
        return found is not None and bool(found[1]) and ACTIONS[found[0].partition(':')[0]][2] in ('text', 'app_text')

    @staticmethod
    def in_words(text):
        """Digits written by the speech-to-text become the words of the list: « sortie 2 », « sortie deux »."""
        return re.sub(r'\b\d{1,3}\b', lambda m: normalize(NUMBERS.get(int(m[0]), m[0])), normalize(text))

    def begins(self, text):
        """The sentence being said may still become a command."""
        start = self.in_words(text)
        return bool(start) and (any(sentence.startswith(start) for sentence in (*self.sentences, *(self.titles if PANEL_OPEN else ()), *(self.answers if CONFIRMING else ())))
                                or any(re.match(r'\W*' + before + r'\b', text, re.I) or before.startswith(start) for before in self.free_starts))

    def near(self, text, said):
        """What the speech-to-text wrote for commands Vosk has just heard: « Oui. Faire mes commandes » for « fermez commandes »."""
        heard, said = fold(self.in_words(text)), fold(said)
        return len(heard.split()) <= len(said.split()) + 2 and SequenceMatcher(None, heard, said).ratio() >= 0.5

    def attempt(self, text, heard):
        """A command said badly or by halves, so not done: « claude texte claude zone de texte », written « Cloud text, Cloud zone
        the text ». heard: the last sentences of Vosk. The words of Vosk when both heard the same thing, a whole command in it; else ''.
        0.7: on 1,225 real sentences, everything above was a command, and every conversation was under 0.6."""
        written = fold(self.in_words(text))
        for count in range(1, min(3, len(heard)) + 1):
            said = ' '.join(heard[-count:])
            folded = fold(said)
            if '[unk]' in said or len(folded.split()) < 2 or SequenceMatcher(None, written, folded).ratio() < 0.7:
                continue
            if any(' ' in command and ' ' + command + ' ' in ' ' + folded + ' ' for command in map(fold, self.sentences)):
                return said
        return ''

    def run(self, identifier, argument=None):
        """Does it and returns (done, short sentence). The panel itself is opened by the interface."""
        action, _, name = identifier.partition(':')
        try:
            if action.startswith(('mio.', 'panel.', 'screen.', 'text.', 'voice.', 'confirm.')):  # done by the window or by Mio
                return True, ''
            item = self.application_of(identifier)
            missing = not_installed(item) if item else ''
            if missing:
                return False, missing
            if action.startswith('claude.'):
                if action == 'claude.write' and not (argument or '').strip():
                    return False, 'Say the words after it.'
                return on_claude(action[7:], item, [int(number) for number in name.split(':') if number], argument)
            if action.startswith('chat.'):
                program, _, screen = name.partition(':')
                item = next((i for i in self.config['apps'] if i['name'] == program), None)
                if item is None:
                    return False, 'No longer in the list.'
                if action == 'chat.write' and not (argument or '').strip():
                    return False, 'Say the words after it.'
                return chat(action[5:], item, int(screen) if screen else None, argument)
            if action == 'app.select':
                program, _, screen = name.rpartition(':')
                item = next((i for i in self.config['apps'] if i['name'] == program), None)
                return (False, 'No longer in the list.') if item is None else select_on(item, int(screen))
            if action in ('app.open_on', 'app.close_on'):
                program, _, screen = name.rpartition(':')
                item = next((i for i in self.config['apps'] if i['name'] == program), None)
                if item is None:
                    return False, 'No longer in the list.'
                return open_on(item, int(screen)) if action == 'app.open_on' else close_on(item, int(screen))
            if action == 'app.move':
                program, start, end = name.rsplit(':', 2)
                item = next((i for i in self.config['apps'] if i['name'] == program), None)
                return (False, 'No longer in the list.') if item is None else move_window(item, int(start), int(end))
            if action == 'app.screen':
                program, _, screen = name.rpartition(':')
                item = next((i for i in self.config['apps'] if i['name'] == program), None)
                return (False, 'No longer in the list.') if item is None else application('screen', item, int(screen))
            if action.startswith(('app.', 'folder.')):
                item = next((i for i in self.config['apps' if action[0] == 'a' else 'folders'] if i['name'] == name), None)
                if item is None:
                    return False, 'No longer in the list.'
                return open_folder(item) if action == 'folder.open' else application(action[4:], item)
            if action == 'output.use':
                item = next((i for i in self.config['outputs'] if i['target'] == name), None)
                if item is None:
                    return False, 'No longer in the list.'
                use_output(name)
                return True, 'Sound: ' + item['name']
            if action.startswith('volume.'):
                return volume(action[7:], argument)
            if action.startswith(('youtube.', 'google.', 'tab.', 'page.', 'link.', 'favorite.', 'web.', 'vpn.')):
                import tabs
                return tabs.run(action, argument if argument is not None else name)
            if action.startswith('video.'):
                level = argument if argument is not None else int(name) if name.isdigit() else None
                return video(action[6:], level)
            if action.startswith('media.'):
                player = PLAYER if PLAYER and _user().IsWindow(wintypes.HWND(PLAYER)) else None
                return media(action[6:], player_program(player) if player else None)
            return False, 'Unknown command.'
        except OSError as error:
            return False, (error.strerror or str(error))[:160]


# ---------- windows ----------
def _user():
    user = ctypes.WinDLL('user32', use_last_error=True)
    for function in ('IsIconic', 'IsWindowVisible', 'SetForegroundWindow', 'GetWindowTextLengthW'):
        getattr(user, function).argtypes = [wintypes.HWND]
    user.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
    user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user.GetWindow.argtypes, user.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    user.GetForegroundWindow.restype = wintypes.HWND
    return user


def program_of(window):
    """File name of the program of this window, in lower case."""
    pid = wintypes.DWORD()
    ctypes.WinDLL('user32').GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(pid))
    return program_of_process(pid.value)


def program_of_process(pid):
    """File name of the program of this process, in lower case."""
    kernel = ctypes.WinDLL('kernel32')
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    process = kernel.OpenProcess(0x1000, False, pid)
    if not process:
        return ''
    try:
        size, path = wintypes.DWORD(1024), ctypes.create_unicode_buffer(1024)
        return os.path.basename(path.value).casefold() if kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)) else ''
    finally:
        kernel.CloseHandle(process)


def windows_of(item):
    """Open windows of an application, the last used first."""
    import apps
    user, found, titled = _user(), [], []
    identifier = apps.identifier_of(item).casefold()
    program = os.path.basename(identifier or item['target'].casefold())
    # Title of the window in the language of Windows: the name, or the words said without « le », « la »...
    titles = [normalize(item['name'])] + [word for word in normalize(item['spoken']).split() if len(word) > 4]
    cloaked = ctypes.c_int()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(window, _):
        if not user.IsWindowVisible(window) or not user.GetWindowTextLengthW(window) or user.GetWindow(window, 4):  # 4: owner
            return True
        ctypes.WinDLL('dwmapi').DwmGetWindowAttribute(wintypes.HWND(window), 14, ctypes.byref(cloaked), 4)
        if cloaked.value:  # kept in memory by Windows, not really open
            return True
        title = ctypes.create_unicode_buffer(400)
        user.GetWindowTextW(wintypes.HWND(window), title, 400)
        owner = program_of(window)
        # Store applications and shortcuts: the program is another one, the title tells.
        by_title = owner == 'applicationframehost.exe' or program.endswith('.lnk') or bool(identifier)
        if title.value == 'Program Manager':
            return True
        if owner == program or identifier and apps.window_identifier(window).casefold() == identifier:
            found.append(window)
        elif by_title and any(text in normalize(title.value) for text in titles) and not (
                owner in apps.BROWSERS and not any(owner[:-4] in text for text in titles)):  # a web page may bear the name of the application
            titled.append(window)
        return True
    user.EnumWindows(visit, 0)
    return found or titled


def not_installed(item):
    """Warning for an application of the list this computer does not have; '' when it is there."""
    import apps
    return '' if windows_of(item) or apps.launch_target(item) else item['name'] + ': not installed on this PC'


def bring_to_front(window):
    user = _user()
    if user.IsIconic(window):
        user.ShowWindowAsync(window, 9)  # SW_RESTORE
    elif user.GetForegroundWindow() == window:
        return
    # Windows only lets the program in use change the front window: a released Alt key lifts that limit.
    # Alt alone opens the menu of a program, which would then take the letters typed: 0xE8, a key nothing uses, prevents it.
    for key, state in ((0x12, 0), (0xE8, 0), (0xE8, 2), (0x12, 2)):
        user.keybd_event(key, 0, state, 0)
    user.SetForegroundWindow(window)


def on_screen(window, number):
    """Moves the window to the screen with this number (given by Windows, as in « capture un »), full size."""
    place = dict(screens()).get(number)
    if place is None:
        return False
    user = _user()
    user.SetThreadDpiAwarenessContext.restype, user.SetThreadDpiAwarenessContext.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    before = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # real pixels, even on an enlarged screen
    try:
        user.ShowWindow(window, 9)  # SW_RESTORE: a maximized window cannot be moved
        left, top, right, bottom = place
        user.SetWindowPos(window, None, left + 40, top + 40, (right - left) * 2 // 3, (bottom - top) * 2 // 3, 0x0014)
        user.ShowWindow(window, 3)  # SW_MAXIMIZE, on the screen it is on now
    finally:
        user.SetThreadDpiAwarenessContext(before)
    bring_to_front(window)
    return True


def half_screen(window, side):
    """Puts the window on one half of the screen it is on, beside the taskbar."""
    class Monitor(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('whole', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
    user, dwm = _user(), ctypes.WinDLL('dwmapi')
    user.SetThreadDpiAwarenessContext.restype, user.SetThreadDpiAwarenessContext.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    user.MonitorFromWindow.restype, user.MonitorFromWindow.argtypes = wintypes.HANDLE, [wintypes.HWND, wintypes.DWORD]
    user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    before = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # real pixels, even on an enlarged screen
    try:
        user.ShowWindow(window, 9)  # SW_RESTORE: a maximized window cannot be moved
        screen = Monitor(size=ctypes.sizeof(Monitor))
        user.GetMonitorInfoW(user.MonitorFromWindow(window, 2), ctypes.byref(screen))
        area, middle = screen.work, (screen.work.left + screen.work.right) // 2
        left, right = (area.left, middle) if side == 'left' else (middle, area.right)
        for _ in range(2):  # the border may change on a screen with another scale
            outer, seen = wintypes.RECT(), wintypes.RECT()
            user.GetWindowRect(window, ctypes.byref(outer))
            if dwm.DwmGetWindowAttribute(wintypes.HWND(window), 9, ctypes.byref(seen), ctypes.sizeof(seen)):
                seen = outer  # invisible border of Windows 10: without it a gap shows between the two halves
            user.SetWindowPos(window, None, left - (seen.left - outer.left), area.top - (seen.top - outer.top),
                              right - left + (seen.left - outer.left) + (outer.right - seen.right),
                              area.bottom - area.top + (seen.top - outer.top) + (outer.bottom - seen.bottom), 0x0014)
            time.sleep(0.05)
    finally:
        user.SetThreadDpiAwarenessContext(before)
    bring_to_front(window)


def application(action, item, screen=None):
    name, windows = item['name'], windows_of(item)
    if action == 'open':  # one more window each time; « … devant » brings back the one already open
        import apps
        os.startfile(apps.launch_target(item) or item['target'])
        return True, name + ': opened'
    if not windows:
        return False, name + ' is not open'
    if action == 'front':
        bring_to_front(windows[0])
        return True, name + ': in front'
    if action == 'screen':
        if not on_screen(windows[0], screen):
            return False, 'No screen with this number'
        return True, f'{name}: screen {screen}'
    if action in ('left', 'right'):
        half_screen(windows[0], action)
        return True, name + (': on the left' if action == 'left' else ': on the right')
    if action == 'close':
        _user().PostMessageW(windows[0], 0x0010, 0, 0)  # WM_CLOSE: it may ask to save
        return True, name + ': asked to close'
    _user().ShowWindowAsync(windows[0], 6 if action == 'minimize' else 3)
    return True, name + (': minimized' if action == 'minimize' else ': maximized')


def screen_of(window):
    """Number of the screen where the middle of this window is (as in « capture un »), else None."""
    user = _user()
    user.SetThreadDpiAwarenessContext.restype, user.SetThreadDpiAwarenessContext.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    area = wintypes.RECT()
    before = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # real pixels, as screens()
    try:
        user.GetWindowRect(wintypes.HWND(window), ctypes.byref(area))
    finally:
        user.SetThreadDpiAwarenessContext(before)
    x, y = (area.left + area.right) // 2, (area.top + area.bottom) // 2
    return next((number for number, (left, top, right, bottom) in screens() if left <= x < right and top <= y < bottom), None)


def open_on(item, screen):
    """One more window of this program, then full size on this screen, once Windows shows it."""
    name = item['name']
    if screen not in dict(screens()):
        return False, 'No screen with this number'
    import apps
    before = set(windows_of(item))
    os.startfile(apps.launch_target(item) or item['target'])
    end = time.monotonic() + 15  # a program may be slow to open
    while time.monotonic() < end:
        new = [window for window in windows_of(item) if window not in before]
        if new:
            time.sleep(0.3)  # the program first places its window itself
            on_screen(new[0], screen)
            return True, f'{name}: opened on screen {screen}'
        time.sleep(0.1)
    return False, f'{name}: opened, but its new window was not seen'


class _Key(ctypes.Structure):
    _fields_ = [('vk', wintypes.WORD), ('scan', wintypes.WORD), ('flags', wintypes.DWORD), ('time', wintypes.DWORD), ('extra', ctypes.c_size_t)]


class _Input(ctypes.Structure):
    class _Kind(ctypes.Union):
        _fields_ = [('key', _Key), ('room', ctypes.c_byte * 32)]  # as big as the mouse input of Windows
    _anonymous_ = ('kind',)
    _fields_ = [('type', wintypes.DWORD), ('kind', _Kind)]


def type_text(text):
    """Types these letters in the window in front, as the keyboard does, accents and emoji included."""
    units = struct.unpack(f'<{len(text.encode("utf-16-le")) // 2}H', text.encode('utf-16-le'))
    keys = [_Input(type=1, key=_Key(0, unit, 0x4 | up, 0, 0)) for unit in units for up in (0, 0x2)]  # KEYEVENTF_UNICODE, then KEYUP
    if keys:
        _user().SendInput(len(keys), (_Input * len(keys))(*keys), ctypes.sizeof(_Input))


CHAT_WINDOWS = {}  # program -> its window chosen by « … écran N zone de texte »: kept until another is chosen


def message_boxes(page, root):
    """(every text box, those where a message can be written); the caller releases the first ones.
    Never the address bar of a browser nor a terminal. The rich text editor of chat programs comes before plain boxes."""
    import tabs
    for attempt in range(3):  # a program built on Chromium describes itself once asked
        boxes = page.inside(root, 50004, None)
        kinds = [(box, set((page.read(box, tabs.CLASS) or '').split())) for box in boxes if not page.read(box, 30019) and page.read(box, 30009)]
        kinds = [(box, kind) for box, kind in kinds if not {'OmniboxViewViews', 'urlbar-input', 'xterm-helper-textarea'} & kind]
        usable = [box for box, kind in kinds if 'ProseMirror' in kind] or [box for box, _kind in kinds]
        if usable or attempt == 2:
            return boxes, usable
        _release(*boxes)
        time.sleep(0.5)


STOP_BUTTON = re.compile(r'(?:stop|arrêter|interrompre|interrupt|停止)', re.I)


def stop_answer(item):
    """Presses the square button beside the message box, there only while the program answers. The window stays where it is."""
    import tabs
    name, windows = item['name'], windows_of(item)
    if not windows:
        return False, name + ' is not open'
    chosen = CHAT_WINDOWS.get(name)
    with tabs.Strip() as page:
        for window in sorted(windows, key=lambda one: one != chosen):
            if _user().IsIconic(window):
                bring_to_front(window)  # a minimized window does not say where its buttons are
            root = page.root(window)
            boxes, buttons = [], []

            def squares():
                """Beside a message box only: other parts of the window may have a « Stop » too."""
                found, places = page.inside(root, tabs.BUTTON, None), [page.rectangle(box) for box in usable]
                buttons.extend(found)
                beside = []
                for button in found:
                    if STOP_BUTTON.match(page.read(button, tabs.NAME) or '') and page.read(button, 30010):
                        spot = page.rectangle(button)
                        near = 3 * (spot.bottom - spot.top)
                        if any(spot.left >= box.left and box.top - near <= spot.top and spot.bottom <= box.bottom + near for box in places):
                            beside.append(button)
                return beside
            try:
                boxes, usable = message_boxes(page, root)
                square = squares()
                if not square:
                    continue
                if page.press(square[0]):
                    end = time.monotonic() + 2
                    while time.monotonic() < end:
                        time.sleep(0.1)
                        if not squares():
                            return True, name + ': stopped'
                return False, name + ': its stop button did not answer'
            finally:
                _release(*buttons, *boxes, root)
    return False, name + ': nothing to stop'


def chat(what, item, screen=None, words=None):
    """The message box of a chat program (Claude…): put the cursor in it, write in it, or send with Enter.
    The window on this screen is chosen and kept; then the one chosen before while it is open, else the one used last.
    Never a password box, never the address bar of a browser."""
    import tabs
    name = item['name']
    windows = [one for one in windows_of(item) if screen is None or screen_of(one) == screen]
    if not windows:
        return False, f'{name}: no window on screen {screen}' if screen else name + ' is not open'
    window = windows[0] if screen is not None or CHAT_WINDOWS.get(name) not in windows else CHAT_WINDOWS[name]
    if screen is not None:
        CHAT_WINDOWS[name] = window
    bring_to_front(window)
    with tabs.Strip() as page:
        root = page.root(window)
        boxes = []
        try:
            boxes, usable = message_boxes(page, root)
            if not usable:
                return False, name + ': no message box'
            area = lambda box: (lambda r: (r.right - r.left) * (r.bottom - r.top))(page.rectangle(box))
            box = next((one for one in usable if page.read(one, tabs.FOCUSED)), None) or max(usable, key=area)
            _call(box, 3)  # SetFocus
            end = time.monotonic() + 1
            while _user().GetForegroundWindow() != window and time.monotonic() < end:
                time.sleep(0.02)
            if what in ('write', 'send', 'clear') and _user().GetForegroundWindow() != window:
                return False, name + ': did not come to the front'  # never a word in another window
            while what in ('write', 'send', 'clear') and not page.read(box, tabs.FOCUSED):
                if time.monotonic() > end:
                    return False, name + ': the cursor is not in its message box'  # never a word nor Enter anywhere else
                time.sleep(0.02)
            if what == 'write':
                type_text(' '.join(words.split()))
                time.sleep(0.2)
                if not page.read(box, tabs.FOCUSED):
                    return False, name + ': the cursor is not in its message box'
                return True, name + ': written'
            if what == 'clear':  # Ctrl+A only selects this box, then Delete
                for key, state in ((0x11, 0), (0x41, 0), (0x41, 2), (0x11, 2), (0x2E, 0), (0x2E, 2)):
                    _user().keybd_event(key, 0, state, 0)
                return True, name + ': message box erased'
            if what == 'send':
                _user().keybd_event(0x0D, 0, 0, 0)
                _user().keybd_event(0x0D, 0, 2, 0)
                return True, name + ': sent'
            return True, name + ': message box'
        finally:
            _release(*boxes, root)


# ---------- the player: any program playing a video or music ----------
PLAYER = None  # the window chosen by « sélection player écran N », kept until the next choice
NOT_PLAYERS = ('python.exe', 'pythonw.exe', 'mio avatar.exe')  # Mio herself and her avatar


def sounding():
    """Programs that have a sound in the Windows mixer now: {program: [simple volume of each of its sounds]}; the caller releases them."""
    ole, out = ctypes.WinDLL('ole32'), ctypes.POINTER(ctypes.c_void_p)
    enumerator, device, manager, sessions = (ctypes.c_void_p() for _ in range(4))
    found = {}
    try:
        if ole.CoCreateInstance(ctypes.byref(_GUID('BCDE0395-E52F-467C-8E3D-C4579291692E')), None, 23,
                                ctypes.byref(_GUID('A95664D2-9614-4F35-A746-DE8DB63617E6')), ctypes.byref(enumerator)) < 0:
            raise OSError(0, 'No sound output')
        _call(enumerator, 4, 0, 1, ctypes.byref(device), types=(ctypes.c_int, ctypes.c_int, out))  # speakers, multimedia
        _call(device, 3, ctypes.byref(_GUID('77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F')), 23, None, ctypes.byref(manager),
              types=(ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, out))  # IAudioSessionManager2
        _call(manager, 5, ctypes.byref(sessions), types=(out,))
        count = ctypes.c_int()
        _call(sessions, 3, ctypes.byref(count), types=(ctypes.POINTER(ctypes.c_int),))
        for index in range(count.value):
            session, second, volume, pid = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), wintypes.DWORD()
            try:
                _call(sessions, 4, index, ctypes.byref(session), types=(ctypes.c_int, out))
                _call(session, 0, ctypes.byref(_GUID('BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D')), ctypes.byref(second), types=(ctypes.c_void_p, out))
                _call(second, 14, ctypes.byref(pid), types=(ctypes.POINTER(wintypes.DWORD),))
                program = program_of_process(pid.value) if pid.value else ''
                if program:
                    _call(session, 0, ctypes.byref(_GUID('87CE5498-68D6-44E5-9215-6DA47EF883D8')), ctypes.byref(volume), types=(ctypes.c_void_p, out))
                    found.setdefault(program, []).append(volume)
                    volume = ctypes.c_void_p()
            finally:
                _release(session, second, volume)
        return found
    finally:
        _release(sessions, manager, device, enumerator)


def player_program(window):
    """The program that plays the sound of this window: an application of the Start menu has its frame in another one."""
    program = program_of(window)
    if program != 'applicationframehost.exe':
        return program
    user, inner = _user(), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(child, _):
        other = program_of(child)
        if other and other != program:
            inner.append(other)
        return not inner
    user.EnumChildWindows(wintypes.HWND(window), visit, 0)
    return inner[0] if inner else program


def windows_on(screen=None):
    """Visible windows, in front first, on this screen if one is given."""
    user, cloaked, found = _user(), ctypes.c_int(), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(window, _):
        if user.IsWindowVisible(window) and user.GetWindowTextLengthW(window) and not user.GetWindow(window, 4):
            ctypes.WinDLL('dwmapi').DwmGetWindowAttribute(wintypes.HWND(window), 14, ctypes.byref(cloaked), 4)
            if not cloaked.value and program_of(window) not in NOT_PLAYERS + ('explorer.exe',) and (screen is None or screen_of(window) == screen):
                found.append(window)
        return True
    user.EnumWindows(visit, 0)
    return found


def _with_sounds(work):
    ole = ctypes.WinDLL('ole32')
    started = ole.CoInitializeEx(None, 0) >= 0
    sounds = {}
    try:
        sounds = sounding()
        return work(sounds)
    finally:
        _release(*(volume for volumes in sounds.values() for volume in volumes))
        if started:
            ole.CoUninitialize()


def choose_player(screen=None):
    """The window on this screen that plays a sound, else the one in front there. Without a screen: the window in front that plays one."""
    global PLAYER
    windows = windows_on(screen)
    playing = _with_sounds(lambda sounds: [window for window in windows if player_program(window) in sounds])
    chosen = (playing or (windows if screen is not None else []))[:1]
    if not chosen:
        return None
    if screen is not None:
        PLAYER = chosen[0]
    return chosen[0]


def the_player():
    """The player chosen before while its window is open, else the window in front that plays a sound."""
    if PLAYER and _user().IsWindow(wintypes.HWND(PLAYER)) and _user().IsWindowVisible(wintypes.HWND(PLAYER)):
        return PLAYER
    return choose_player()


def press_escape():
    """The real key of the keyboard, for any player; the window in front when nothing plays."""
    window = the_player() or next(iter(windows_on()), None)
    if window is None:
        return False, 'No window open'
    name = player_program(window)[:-4]
    bring_to_front(window)
    end = time.monotonic() + 1
    while _user().GetForegroundWindow() != window:
        if time.monotonic() > end:
            return False, name + ': did not come to the front'  # never the key in another window
        time.sleep(0.02)
    _user().keybd_event(0x1B, 0, 0, 0)
    _user().keybd_event(0x1B, 0, 2, 0)
    return True, name + ': Escape'


def video(what, level=None):
    """The player chosen: its own volume bar when it shows it (YouTube), else its volume in the Windows mixer.
    Mute and sound back: in the mixer, for every player."""
    if what == 'escape':
        return press_escape()
    if what == 'select':
        window = choose_player(level)
        if window is None:
            return False, f'Nothing on screen {level}'
        return True, f'Player: {player_program(window)[:-4]}, screen {level}'
    window = the_player()
    if window is None:
        return False, 'No player: choose one with the command “select player”'
    program = player_program(window)
    title = ctypes.create_unicode_buffer(300)
    _user().GetWindowTextW(wintypes.HWND(window), title, 300)
    if what in ('volume', 'up', 'down') and 'youtube' in title.value.casefold():
        import tabs
        done = tabs.youtube_volume(level, 0) if what == 'volume' else tabs.youtube_volume(change=10 if what == 'up' else -10)
        if done[0]:
            return True, done[1] + ' (' + 'player bar' + ')'

    def work(sounds):
        volumes = sounds.get(program)
        if not volumes:
            return False, program[:-4] + ': no sound in the mixer'
        if what in ('mute', 'sound'):
            for one in volumes:
                _call(one, 5, what == 'mute', None, types=(wintypes.BOOL, ctypes.c_void_p))
            return True, program[:-4] + (': muted' if what == 'mute' else ': sound back')
        now = ctypes.c_float()
        _call(volumes[0], 4, ctypes.byref(now), types=(ctypes.POINTER(ctypes.c_float),))
        wanted = level if what == 'volume' else round(now.value * 100) + (10 if what == 'up' else -10)
        wanted = max(0, min(100, int(wanted)))
        for one in volumes:
            _call(one, 3, ctypes.c_float(wanted / 100), None, types=(ctypes.c_float, ctypes.c_void_p))
        return True, f'{program[:-4]}: {wanted} % (mixer)'
    return _with_sounds(work)


def select_on(item, screen):
    """The window of this program on this screen becomes the active one, as after a click in it.
    The commands for the browser in use (tabs, pages, YouTube) then act in it."""
    name = item['name']
    window = next((one for one in windows_of(item) if screen_of(one) == screen), None)
    if window is None:
        return False, f'{name}: no window on screen {screen}'
    bring_to_front(window)
    return True, f'{name}: selected on screen {screen}'


def close_on(item, screen):
    """Closes the window of this program that is on this screen: it may ask to save."""
    name = item['name']
    window = next((one for one in windows_of(item) if screen_of(one) == screen), None)
    if window is None:
        return False, f'{name}: no window on screen {screen}'
    _user().PostMessageW(window, 0x0010, 0, 0)  # WM_CLOSE
    return True, f'{name}: asked to close on screen {screen}'


def move_window(item, start, end):
    """The window of this program on the screen start goes to the screen end, full size."""
    name = item['name']
    window = next((one for one in windows_of(item) if screen_of(one) == start), None)
    if window is None:
        return False, f'{name}: no window on screen {start}'
    if not on_screen(window, end):
        return False, 'No screen with this number'
    return True, f'{name}: screen {start} → {end}'


def on_claude(action, item, numbers, text=None):
    """Commands of the section of Claude; numbers: the screens said."""
    screen = numbers[0] if numbers else None
    if action in ('write', 'send', 'clear', 'focus'):
        return chat(action, item, screen, text)
    if action == 'stop':
        return stop_answer(item)
    if action == 'move':
        return move_window(item, *numbers)
    if action == 'close_on':
        return close_on(item, screen)
    windows = windows_of(item)
    if action == 'open_on' and not windows:
        return open_on(item, screen)
    if action == 'select' or action == 'open_on' and any(screen_of(window) == screen for window in windows):
        return select_on(item, screen)
    return application('screen' if action == 'open_on' else action, item, screen)


def open_folder(item):
    if not item['target'].casefold().startswith('shell:') and not os.path.isdir(item['target']):
        return False, item['name'] + ': folder not found'
    os.startfile(item['target'])
    return True, item['name'] + ': opened'


# ---------- sound and music (Windows interfaces called directly, nothing to install) ----------
class _GUID(ctypes.Structure):
    _fields_ = [('a', ctypes.c_uint32), ('b', ctypes.c_uint16), ('c', ctypes.c_uint16), ('d', ctypes.c_ubyte * 8)]

    def __init__(self, text):
        super().__init__()
        if ctypes.WinDLL('ole32').CLSIDFromString(ctypes.c_wchar_p('{' + text + '}'), ctypes.byref(self)):
            raise ValueError(text)


def _call(pointer, index, *arguments, types=()):
    """Method number `index` of a Windows object; an error code becomes OSError."""
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    code = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[index])(pointer, *arguments)
    if code < 0:
        raise OSError(code, 'Windows refused (0x%08X)' % (code & 0xFFFFFFFF))


def _release(*pointers):
    for pointer in pointers:
        if pointer:
            _call(pointer, 2)


def volume(action, percent=None):
    ole = ctypes.WinDLL('ole32')
    started = ole.CoInitializeEx(None, 0) >= 0
    enumerator, device, endpoint = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    out = ctypes.POINTER(ctypes.c_void_p)
    try:
        code = ole.CoCreateInstance(ctypes.byref(_GUID('BCDE0395-E52F-467C-8E3D-C4579291692E')), None, 23,
                                    ctypes.byref(_GUID('A95664D2-9614-4F35-A746-DE8DB63617E6')), ctypes.byref(enumerator))
        if code < 0:
            raise OSError(code, 'No sound output')
        _call(enumerator, 4, 0, 1, ctypes.byref(device), types=(ctypes.c_int, ctypes.c_int, out))
        _call(device, 3, ctypes.byref(_GUID('5CDF2C82-841E-4546-9722-0CF74078229A')), 23, None, ctypes.byref(endpoint),
              types=(ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, out))
        if action in ('off', 'on'):
            _call(endpoint, 14, action == 'off', None, types=(ctypes.c_int, ctypes.c_void_p))
            return True, 'Sound off' if action == 'off' else 'Sound on'
        level = ctypes.c_float()
        _call(endpoint, 9, ctypes.byref(level), types=(ctypes.POINTER(ctypes.c_float),))
        now = round(level.value * 100)
        if action == 'read':
            return True, now
        wanted = max(0, min(100, {'set': percent, 'up': now + STEP, 'down': now - STEP}[action]))
        _call(endpoint, 7, wanted / 100, None, types=(ctypes.c_float, ctypes.c_void_p))
        return True, f'Volume {wanted} %'
    finally:
        _release(endpoint, device, enumerator)
        if started:
            ole.CoUninitialize()


def _text(pointer):
    value = ctypes.cast(pointer, ctypes.c_wchar_p).value
    ctypes.WinDLL('ole32').CoTaskMemFree(pointer)
    return value


def outputs():
    """Sound outputs in use: [(identifier, name, default)], as in the Windows sound menu."""
    ole, out = ctypes.WinDLL('ole32'), ctypes.POINTER(ctypes.c_void_p)
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    started = ole.CoInitializeEx(None, 0) >= 0
    enumerator, default, devices = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()

    class Key(ctypes.Structure):
        _fields_ = [('group', _GUID), ('number', ctypes.c_uint32)]

    class Value(ctypes.Structure):
        _fields_ = [('kind', ctypes.c_uint16), ('spare', ctypes.c_uint16 * 3), ('pointer', ctypes.c_void_p), ('more', ctypes.c_void_p)]

    def identifier(device):
        pointer = ctypes.c_void_p()
        _call(device, 5, ctypes.byref(pointer), types=(out,))
        return _text(pointer)
    try:
        code = ole.CoCreateInstance(ctypes.byref(_GUID('BCDE0395-E52F-467C-8E3D-C4579291692E')), None, 23,
                                    ctypes.byref(_GUID('A95664D2-9614-4F35-A746-DE8DB63617E6')), ctypes.byref(enumerator))
        if code < 0:
            raise OSError(code, 'No sound output')
        _call(enumerator, 3, 0, 1, ctypes.byref(devices), types=(ctypes.c_int, ctypes.c_uint32, out))
        count, found = ctypes.c_uint32(), []
        _call(devices, 3, ctypes.byref(count), types=(ctypes.POINTER(ctypes.c_uint32),))
        if not count.value:
            return []
        _call(enumerator, 4, 0, 1, ctypes.byref(default), types=(ctypes.c_int, ctypes.c_int, out))
        chosen = identifier(default)
        for index in range(count.value):
            device, store, value = ctypes.c_void_p(), ctypes.c_void_p(), Value()
            try:
                _call(devices, 4, index, ctypes.byref(device), types=(ctypes.c_uint32, out))
                _call(device, 4, 0, ctypes.byref(store), types=(ctypes.c_uint32, out))
                _call(store, 5, ctypes.byref(Key(_GUID('A45C254E-DF1C-4EFD-8020-67D146A850E0'), 14)), ctypes.byref(value), types=(ctypes.c_void_p, ctypes.c_void_p))
                name, key = ctypes.cast(value.pointer, ctypes.c_wchar_p).value, identifier(device)
                found.append((key, name, key == chosen))
            finally:
                ole.PropVariantClear(ctypes.byref(value))
                _release(store, device)
        return found
    finally:
        _release(devices, default, enumerator)
        if started:
            ole.CoUninitialize()


def use_output(identifier):
    """Windows sends its sound to this output, for music and for calls, as a click in its sound menu."""
    ole = ctypes.WinDLL('ole32')
    started, policy = ole.CoInitializeEx(None, 0) >= 0, ctypes.c_void_p()
    try:
        code = ole.CoCreateInstance(ctypes.byref(_GUID('870AF99C-171D-4F9E-AF0D-E63DF40C2BC9')), None, 23,
                                    ctypes.byref(_GUID('F8679F50-850A-41CF-9C72-430F290290C8')), ctypes.byref(policy))
        if code < 0:
            raise OSError(code, 'This Windows does not let programs change the output')
        for role in range(3):
            _call(policy, 13, identifier, role, types=(ctypes.c_wchar_p, ctypes.c_int))
    finally:
        _release(policy)
        if started:
            ole.CoUninitialize()


def _finished(operation, timeout=3):
    """Waits for a Windows asynchronous operation."""
    info, status = ctypes.c_void_p(), ctypes.c_int()
    _call(operation, 0, ctypes.byref(_GUID('00000036-0000-0000-C000-000000000046')), ctypes.byref(info), types=(ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
    try:
        end = time.monotonic() + timeout
        while True:
            _call(info, 7, ctypes.byref(status), types=(ctypes.POINTER(ctypes.c_int),))
            if status.value:
                break
            if time.monotonic() > end:
                raise OSError(0, 'The player does not answer')
            time.sleep(0.01)
        if status.value != 1:
            raise OSError(0, 'The player refused')
    finally:
        _release(info)


def media(action, program=None):
    """The chosen player's own session (browser, VLC, Spotify...), else the one Windows considers current, with real Play and Pause, not a toggle.
    program: file name of the chosen player (« firefox.exe »), as Windows names its session, or its name without « .exe »."""
    runtime = ctypes.WinDLL('combase')
    started = runtime.RoInitialize(1) >= 0
    name, text = ctypes.c_void_p(), 'Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager'
    factory, asked, manager, session, order = (ctypes.c_void_p() for _ in range(5))
    out = ctypes.POINTER(ctypes.c_void_p)
    try:
        runtime.WindowsCreateString(ctypes.c_wchar_p(text), len(text), ctypes.byref(name))
        code = runtime.RoGetActivationFactory(name, ctypes.byref(_GUID('2050C4EE-11A0-57DE-AED7-C97C70338245')), ctypes.byref(factory))
        if code < 0:
            raise OSError(code, 'This Windows cannot control the player')
        _call(factory, 6, ctypes.byref(asked), types=(out,))
        _finished(asked)
        _call(asked, 8, ctypes.byref(manager), types=(out,))
        if program:
            runtime.WindowsGetStringRawBuffer.restype = ctypes.c_wchar_p
            sessions, size = ctypes.c_void_p(), ctypes.c_uint32()
            _call(manager, 7, ctypes.byref(sessions), types=(out,))
            try:
                _call(sessions, 7, ctypes.byref(size), types=(ctypes.POINTER(ctypes.c_uint32),))
                for index in range(size.value):
                    one, app = ctypes.c_void_p(), ctypes.c_void_p()
                    _call(sessions, 6, index, ctypes.byref(one), types=(ctypes.c_uint32, out))
                    _call(one, 6, ctypes.byref(app), types=(out,))
                    said = (runtime.WindowsGetStringRawBuffer(app, None) or '').casefold()
                    runtime.WindowsDeleteString(app)
                    if said == program or program[:-4] in said:
                        session = one
                        break
                    _release(one)
            finally:
                _release(sessions)
        if not session:
            _call(manager, 6, ctypes.byref(session), types=(out,))
        if not session:
            return False, 'No music is open'
        if action == 'read':
            return True, 'A player is open'
        _call(session, {'play': 10, 'pause': 11, 'next': 16, 'previous': 17}[action], ctypes.byref(order), types=(out,))
        _finished(order)
        done = ctypes.c_ubyte()
        _call(order, 8, ctypes.byref(done), types=(ctypes.POINTER(ctypes.c_ubyte),))
        return (True, {'play': 'Music: play', 'pause': 'Music: pause', 'next': 'Next song', 'previous': 'Previous song'}[action]) if done.value else (False, 'The player refused')
    finally:
        _release(order, session, manager, asked, factory)
        runtime.WindowsDeleteString(name)
        if started:
            runtime.RoUninitialize()
