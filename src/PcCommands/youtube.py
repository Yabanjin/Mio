"""YouTube in the user's own browser: open, search, choose a video by words of its title, skip an ad.

The page is read and pressed through the accessibility of Windows, as a screen reader does: names of the links, then one press.
No key, no download, nothing blocked; YouTube shows its own page, with its own rules."""
import ctypes
import re
import time
from ctypes import wintypes
from difflib import SequenceMatcher
from urllib.parse import parse_qs, quote_plus, urlsplit

import pc_commands as pc

SITE = 'https://www.youtube.com'
SKIP = re.compile(r"(?:ignorer|passer|skip)(?: (?:l annonce|les annonces|la publicite|ad|ads))?")
SKIP_JAPANESE = re.compile('(?:広告を)?スキップ')
BUTTON, LINK = 50000, 50005
NO_TITLE = {'', 'regarder', 'watch', 'watch now', 'regarder maintenant', 'video', 'lire', 'play', '視聴', '見る', '今すぐ見る'}  # links of sponsored cards: no title to choose from


class _Variant(ctypes.Structure):
    _fields_ = [('kind', ctypes.c_uint16), ('spare', ctypes.c_uint16 * 3), ('number', ctypes.c_longlong), ('more', ctypes.c_void_p)]


def windows():
    """Visible windows showing YouTube, the last used first: [(window, title)]."""
    user, pages = pc._user(), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(window, _):
        title = ctypes.create_unicode_buffer(500)
        user.GetWindowTextW(wintypes.HWND(window), title, 500)
        if user.IsWindowVisible(window) and 'youtube' in title.value.casefold():
            pages.append((window, title.value))
        return True
    user.EnumWindows(visit, 0)
    return pages or shown_tab()


def shown_tab():
    """No window shows YouTube: its tab may be open behind another tab. The YouTube tab of the browser
    used last is put in front, so that the command acts on it: [(window, title)], else []."""
    import tabs

    def work(page, window, _root, found):
        youtube = next((tab for tab in found if tabs.YOUTUBE.search(page.read(tab, tabs.NAME))), None)
        if youtube is None:
            return None
        page.select(youtube)
        title = ctypes.create_unicode_buffer(500)

        def shown():
            pc._user().GetWindowTextW(wintypes.HWND(window), title, 500)
            return 'youtube' in title.value.casefold()
        return [(window, title.value)] if tabs._until(shown, 2) else None
    found = tabs._with_tabs(work)
    return found if isinstance(found, list) else []


class Page:
    """What a page shows to a screen reader. Used as: with Page() as page."""

    def __enter__(self):
        self.ole, self.text = ctypes.WinDLL('ole32'), ctypes.WinDLL('oleaut32')
        self.text.SysFreeString.argtypes = self.text.VariantClear.argtypes = [ctypes.c_void_p]
        self.started, self.automation, self.out = self.ole.CoInitializeEx(None, 0) >= 0, ctypes.c_void_p(), ctypes.POINTER(ctypes.c_void_p)
        code = self.ole.CoCreateInstance(ctypes.byref(pc._GUID('FF48DBA4-60EF-4201-AA87-54103EEF594E')), None, 1,
                                         ctypes.byref(pc._GUID('30CBE57D-D9D0-452A-AB13-7AC5AC4825EE')), ctypes.byref(self.automation))
        if code < 0:
            self.__exit__()
            raise OSError(code, 'Windows cannot read this page')
        return self

    def __exit__(self, *_):
        pc._release(self.automation)
        if self.started:
            self.ole.CoUninitialize()

    def start(self, window, kind):
        """Where to look for elements of this kind; the caller releases it."""
        root = ctypes.c_void_p()
        pc._call(self.automation, 6, window, ctypes.byref(root), types=(wintypes.HWND, self.out))
        return root

    def each(self, window, kind, wanted):
        """Goes through the buttons or links of a window; stops when wanted(name, address, press, item) returns True."""
        root, rule, found, count = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int()
        try:
            pc._call(self.automation, 23, 30003, _Variant(kind=3, number=kind), ctypes.byref(rule), types=(ctypes.c_int, _Variant, self.out))
            root = self.start(window, kind)
            pc._call(root, 6, 4, rule, ctypes.byref(found), types=(ctypes.c_int, ctypes.c_void_p, self.out))
            pc._call(found, 3, ctypes.byref(count), types=(ctypes.POINTER(ctypes.c_int),))
            for index in range(count.value):
                item, name, value = ctypes.c_void_p(), ctypes.c_void_p(), _Variant()
                try:
                    pc._call(found, 4, index, ctypes.byref(item), types=(ctypes.c_int, self.out))
                    pc._call(item, 23, ctypes.byref(name), types=(self.out,))
                    if kind == LINK:
                        pc._call(item, 10, 30045, ctypes.byref(value), types=(ctypes.c_int, ctypes.c_void_p))
                    address = ctypes.cast(ctypes.c_void_p(value.number), ctypes.c_wchar_p).value if value.kind == 8 and value.number else ''
                    if wanted(ctypes.cast(name, ctypes.c_wchar_p).value or '', address or '', lambda: self.press(item), item):
                        return True
                except OSError:
                    continue  # the page changed meanwhile
                finally:
                    self.text.SysFreeString(name)
                    self.text.VariantClear(ctypes.byref(value))
                    pc._release(item)
            return False
        finally:
            pc._release(found, rule, root)

    def press(self, item):
        action = ctypes.c_void_p()
        pc._call(item, 14, 10000, ctypes.byref(pc._GUID('FB377FBE-8EA6-46D5-9C73-6499642D3059')), ctypes.byref(action), types=(ctypes.c_int, ctypes.c_void_p, self.out))
        if not action:
            return False
        try:
            pc._call(action, 3)
            return True
        finally:
            pc._release(action)


def video_of(address):
    """Identifier of the video of a link, else ''. Shorts, channels, playlists alone and ads have none."""
    parts = urlsplit(address if '//' in address else SITE + '/' + address.lstrip('/'))
    if parts.hostname not in ('www.youtube.com', 'youtube.com', 'm.youtube.com') or parts.path != '/watch':
        return ''
    return parse_qs(parts.query).get('v', [''])[0]


def channel_of(address):
    """Path of a channel link (« /@name », « /channel/… », « /c/… »), else ''."""
    parts = urlsplit(address if '//' in address else SITE + '/' + address.lstrip('/'))
    if parts.hostname not in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        return ''
    found = re.match(r'/(?:@[^/]+|channel/[^/]+|c/[^/]+|user/[^/]+)', parts.path)
    return 'channel:' + found[0] if found else ''


def videos(page, window, limit=60):
    """Videos and channels on screen now, in reading order: [(identifier, title)]. A video has several links; the longest name is its title."""
    found, seen, shown = {}, set(), page.web_page(window)
    if shown is None:
        return []

    def wanted(name, address, _press, item):
        key = video_of(address) or channel_of(address)
        if key and (key in found or len(found) < limit):
            name = ' '.join(name.split())
            if key not in found or len(name) > len(found[key]):
                found[key] = name
            if key not in seen and page.on_screen(item, shown):
                seen.add(key)
        return False
    page.each(window, LINK, wanted)
    return [(key, title) for key, title in found.items() if key in seen and title.casefold() not in NO_TITLE and not re.fullmatch(r'[\d:. ]+', title)]


def open_site():
    import tabs
    return tabs.open_page(SITE, tabs.YOUTUBE), 'YouTube: opened'


def search(words):
    import tabs
    words = ' '.join(words.strip(' .…,?!').split())[:300]  # every word said, nothing taken off
    if not words:
        return False, 'Nothing to search'
    return tabs.open_page(SITE + '/results?search_query=' + quote_plus(words), tabs.YOUTUBE), 'YouTube: ' + words


SMALL = set("""le la les l de des du d un une et a au aux en sur dans pour par avec ce cet cette ces qui que quoi ou il elle on y je tu moi me mon ma se son sa
    est sont c j s n pa ne plu lance lancer lanc met mettre ouvr celle celui parle dit titre the of and to in on is it with play video videos""".split())


_SAID = {pc.fold(words): str(number) for number, words in pc.NUMBERS.items()}


def _counted(text):
    """Words of a title or of a sentence, with numbers written one way: « cinq », « 5 » and « 05 » are the same."""
    folded = pc.fold(text)
    for words, number in sorted(_SAID.items(), key=lambda one: -len(one[0])):
        folded = re.sub(r'(?<!\S)' + re.escape(words) + r'(?!\S)', number, folded)
    return [str(int(word)) if word.isdigit() else word for word in folded.split()]


def closest(words, titles):
    """Position of the title the sentence speaks about, however long the sentence is: its key words are looked for in every title.
    A word few titles have counts more; the first words of a title break a tie. None when nothing really matches."""
    said = list(dict.fromkeys(w for w in _counted(words) if w not in SMALL)) or _counted(words)
    heard = [[w for w in _counted(title) if w not in SMALL] or _counted(title) for title in titles]
    if not said or not titles:
        return None

    def same(word, other):
        if word.isdigit() or other.isdigit():
            return word == other  # « 5 » is not « 15 »
        return word == other or len(word) > 3 and (other.startswith(word) or SequenceMatcher(None, word, other).ratio() >= 0.8)
    found = [[any(same(word, other) for other in title) for word in said] for title in heard]
    rare = [1 / max(1, sum(row[n] for row in found)) for n in range(len(said))]

    def score(number):
        first = sum(same(a, b) for a, b in zip(said, heard[number])) / len(said)
        return sum(weight for hit, weight in zip(found[number], rare) if hit) + 0.3 * first, sum(found[number])
    best = max(range(len(titles)), key=lambda n: (score(n), -n))
    hits = sum(found[best])
    return best if hits >= 2 or hits and hits >= len(said) / 2 else None


def choose(words):
    """Plays the video on screen whose title has these words."""
    pages = windows()
    if not pages:
        return False, 'No YouTube window'
    from tabs import Strip
    with Strip() as page:
        for window, _title in pages:
            shown = videos(page, window)
            for _ in range(20):  # a browser only describes its page once somebody asks
                if shown:
                    break
                time.sleep(0.1)
                shown = videos(page, window)
            number = closest(words, [title for _key, title in shown])
            if number is None:
                continue
            key, title = shown[number]
            if page.each(window, LINK, lambda _name, address, press, _item: (video_of(address) or channel_of(address)) == key and press()):
                return True, title[:80]
    return False, 'No video on screen with these words'


def skip_ad():
    """Presses the « Skip » button YouTube itself shows: before YouTube offers it, there is nothing to press."""
    pages = windows()
    if not pages:
        return False, 'No YouTube window'

    def wanted(name, _address, press, _item):
        return (SKIP.fullmatch(pc.normalize(name)) or SKIP_JAPANESE.fullmatch(name.strip())) and press()
    with Page() as page:
        for attempt in range(2):  # a browser only describes its page once somebody asks
            if any(page.each(window, BUTTON, wanted) for window, _title in pages):
                return True, 'Ad skipped'
            time.sleep(0.6 * (attempt == 0))
    return False, 'No “Skip” button on YouTube now'
