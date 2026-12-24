"""Chrome and Firefox by voice, the one used last: tabs from left to right, Google, scrolling, and the player of YouTube. Never closes the whole browser.

Read and pressed through the accessibility of Windows, with the same tools as youtube.py."""
import ctypes
import logging
import re
import time
import webbrowser
from ctypes import wintypes
from urllib.parse import quote_plus, urlsplit

import pc_commands as pc
from youtube import _Variant, Page

CHROME = {'name': 'Chrome', 'target': 'chrome.exe', 'spoken': 'chrome'}
FIREFOX = {'name': 'Firefox', 'target': 'firefox.exe', 'spoken': 'firefox'}
BUTTON, TAB, DOCUMENT = 50000, 50019, 50030
NAME, IDENTIFIER, CLASS, SELECTED, SHOWN = 30005, 30011, 30012, 30079, 30045
# class or identifier of the parts of each browser
PARTS = {False: {'tab': 'Tab', 'close': ('TabCloseButton',), 'new': ('NewTabButton', 'TabStripNewTabButton', 'TabStripControlButton')},
         True: {'tab': 'tabbrowser-tab', 'close': ('tab-close-button',), 'new': ('tabs-newtab-button', 'new-tab-button')}}
NOTCH = 106  # pixels Firefox scrolls for one notch of the wheel
YOUTUBE = re.compile(r'(?:^(?:\(\d+\+?\)\s)?|[-–]\s)YouTube(?:\s[-–]\s|$)', re.I)  # « video - YouTube », then what Chrome adds: « – Lecture audio en cours », with no-break spaces


GOOGLE = re.compile(r'(?:^(?:\(\d+\+?\)\s)?|[-–]\s)(?:Recherche Google|Google Search|Google 検索|Google)(?:\s[-–]\s|$)', re.I)  # no-break spaces too


def is_firefox(window):
    return pc.program_of(window) == 'firefox.exe'


class Strip(Page):
    """A window of Chrome or Firefox: tab bar, address, web page."""
    firefox = False  # the window looked at now

    def start(self, window, kind):
        from youtube import LINK
        root = self.root(window)
        if kind != LINK or not self.firefox:
            return root
        page = self.document(root)  # Firefox keeps a hidden new tab ready, with its own links
        if page is None:
            return root
        pc._release(root)
        return page

    def document(self, root):
        """The web page in use, None without one; the caller releases it."""
        pages = self.inside(root, DOCUMENT, None)
        title = self.read(root, NAME)
        page = next((one for one in pages if self.read(one, NAME) and title.startswith(self.read(one, NAME))), pages[0] if pages else None)
        pc._release(*(one for one in pages if one is not page))
        return page

    def read(self, element, number):
        value = _Variant()
        pc._call(element, 10, number, ctypes.byref(value), types=(ctypes.c_int, ctypes.c_void_p))
        try:
            if value.kind == 8:
                return ctypes.cast(ctypes.c_void_p(value.number), ctypes.c_wchar_p).value or '' if value.number else ''
            return bool(value.number & 0xffff) if value.kind == 11 else None
        finally:
            self.text.VariantClear(ctypes.byref(value))

    def inside(self, element, kind, name):
        """Elements of this kind and class (or identifier) under another one; the caller releases them."""
        rule, found, count, kept = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int(), []
        try:
            pc._call(self.automation, 23, 30003, _Variant(kind=3, number=kind), ctypes.byref(rule), types=(ctypes.c_int, _Variant, self.out))
            pc._call(element, 6, 4, rule, ctypes.byref(found), types=(ctypes.c_int, ctypes.c_void_p, self.out))
            pc._call(found, 3, ctypes.byref(count), types=(ctypes.POINTER(ctypes.c_int),))
            for index in range(count.value):
                item = ctypes.c_void_p()
                pc._call(found, 4, index, ctypes.byref(item), types=(ctypes.c_int, self.out))
                try:
                    wanted = name is None or name in (self.read(item, CLASS) or '').split() or name == self.read(item, IDENTIFIER)  # web pages have « tabs » too
                except OSError:
                    wanted = False  # the page changed meanwhile
                kept.append(item) if wanted else pc._release(item)
            return kept
        finally:
            pc._release(found, rule)

    def pattern(self, element, number, interface):
        found = ctypes.c_void_p()
        pc._call(element, 14, number, ctypes.byref(pc._GUID(interface)), ctypes.byref(found), types=(ctypes.c_int, ctypes.c_void_p, self.out))
        return found if found else None

    def root(self, window):
        self.window, self.firefox = window, is_firefox(window)
        element = ctypes.c_void_p()
        pc._call(self.automation, 6, window, ctypes.byref(element), types=(wintypes.HWND, self.out))
        return element

    def rectangle(self, item):
        place = wintypes.RECT()
        pc._call(item, 43, ctypes.byref(place), types=(ctypes.POINTER(wintypes.RECT),))
        return place

    def on_screen(self, item, page):
        """page: rectangle of the web page. A part of the link is enough."""
        place = self.rectangle(item)
        return (min(place.right, page.right) - max(place.left, page.left) > 8
                and min(place.bottom, page.bottom) - max(place.top, page.top) > 8)

    def web_page(self, window):
        """Rectangle of the web page of this window, None without one."""
        root = self.root(window)
        page = self.document(root)
        try:
            return self.rectangle(page) if page is not None else None
        finally:
            pc._release(page, root)

    def address(self, root):
        """(address bar, what it shows)."""
        bars = self.inside(root, 50003, 'urlbar-input') if self.firefox else self.inside(root, 50004, 'OmniboxViewViews')
        if not bars:
            return None, ''
        pc._release(*bars[1:])
        page = self.document(root) if self.firefox else None  # its bar may show the words searched instead of the address
        try:
            return bars[0], self.read(page if page is not None else bars[0], SHOWN) or ''
        finally:
            pc._release(page)

    def go(self, window, root, url):
        """Opens the address in the tab in use, through the address bar."""
        bar, _shown = self.address(root)
        if bar is None:
            return False
        value, text = None, self.text
        text.SysAllocString.restype, text.SysAllocString.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p]
        written = text.SysAllocString(url)
        try:
            pc._call(bar, 3)
            value = self.pattern(bar, 10002, 'A94CD8B1-0844-4CD6-9D2D-640537AB39E9')
            if value is None or not _until(lambda: self.read(bar, FOCUSED), 1):
                return False
            pc._call(value, 3, written, types=(ctypes.c_void_p,))
            user = pc._user()
            for key in (0x2E, 0x0D):  # Delete takes off what the browser adds from its history, then Enter
                user.PostMessageW(window, 0x100, key, 1)
                user.PostMessageW(window, 0x101, key, 0xC0000001)
            return True
        finally:
            text.SysFreeString(written)
            pc._release(bar, value)

    def tabs(self, window):
        """(window element, tabs from left to right)."""
        root = self.root(window)
        return root, sorted(self.inside(root, TAB, PARTS[self.firefox]['tab']), key=lambda item: self.rectangle(item).left)

    def select(self, tab):
        action = ctypes.c_void_p()
        pc._call(tab, 14, 10010, ctypes.byref(pc._GUID('A8EFA66A-0FDA-421A-9194-38021F3578EA')), ctypes.byref(action), types=(ctypes.c_int, ctypes.c_void_p, self.out))
        if not action:
            return False
        try:
            pc._call(action, 3)
            return True
        finally:
            pc._release(action)

    def push(self, element, name):
        """Presses the button of this class."""
        buttons = self.inside(element, BUTTON, name)
        try:
            return bool(buttons) and (self.press(buttons[0]) or self.firefox and self.click(buttons[0]))
        finally:
            pc._release(*buttons)

    def click(self, item):
        """A click sent to the window only: the pointer of the user does not move. For the buttons of Firefox that cannot be pressed."""
        place, user = self.rectangle(item), ctypes.WinDLL('user32')
        point = wintypes.POINT((place.left + place.right) // 2, (place.top + place.bottom) // 2)
        user.ScreenToClient(wintypes.HWND(self.window), ctypes.byref(point))
        for message, held in ((0x200, 0), (0x201, 1), (0x202, 0)):  # move, button down, button up
            pc._user().PostMessageW(self.window, message, held, (point.y & 0xffff) << 16 | point.x & 0xffff)
        return True

    def close(self, root, tabs, tab):
        if len(tabs) == 1 and not self.new_tab(root):
            return False  # closing the last tab would close the browser
        cross = PARTS[self.firefox]['close'][0]
        if self.push(tab, cross):
            return True
        self.select(tab)  # with many tabs, only the one in use shows its button
        return _until(lambda: self.push(tab, cross), 1)

    def new_tab(self, root):
        if not any(self.push(root, name) for name in PARTS[self.firefox]['new']):
            return False
        time.sleep(0.4)
        return True


def browsers():
    """Windows of Chrome and Firefox, the last used first."""
    found, order = set(pc.windows_of(CHROME)) | set(pc.windows_of(FIREFOX)), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(window, _):
        if window in found:
            order.append(window)
        return True
    ctypes.WinDLL('user32').EnumWindows(visit, 0)  # from the front to the back
    return order


def screen_of(window):
    """Number of the screen where Windows puts this window (as in « capture un »), else None."""
    user = pc._user()
    user.MonitorFromWindow.restype, user.MonitorFromWindow.argtypes = ctypes.c_void_p, [wintypes.HWND, wintypes.DWORD]
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    monitor = user.MonitorFromWindow(window, 0)  # 0: none when it is on no screen
    if not monitor:
        return None
    area = wintypes.RECT()
    user.SetThreadDpiAwarenessContext.restype, user.SetThreadDpiAwarenessContext.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    before = user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # real pixels, as pc.screens()
    try:
        user.GetWindowRect(window, ctypes.byref(area))
        x, y = (area.left + area.right) // 2, (area.top + area.bottom) // 2
        return next((number for number, (left, top, right, bottom) in pc.screens() if left <= x < right and top <= y < bottom), None)
    finally:
        user.SetThreadDpiAwarenessContext(before)


def _with_tabs(work, only=None, screen=None):
    """Runs work(page, window, root, tabs) on each window of Chrome or Firefox, the last used first, until it returns an answer.
    only: CHROME or FIREFOX, for a command that names its browser. screen: only the browsers on this screen."""
    windows = browsers() if only is None else pc.windows_of(only)
    if screen is not None:
        windows = [window for window in windows if screen_of(window) == screen]
        if not windows:
            return False, f'No browser on screen {screen}'
    if not windows:
        return False, 'No browser is open'
    with Strip() as page:
        for window in windows:
            root, tabs = page.tabs(window)
            try:
                answer = work(page, window, root, tabs)
                if answer:
                    return answer
            finally:
                pc._release(*tabs, root)
    return None


def use(number, closing, screen=None):
    """Shows or closes the tab at this place of the Chrome window in front, or of the browser on this screen."""
    def work(page, window, root, tabs):
        if not tabs:
            return None  # a window of an installed web application: no tab bar
        if len(tabs) < number:
            return False, 'No tab with this number'
        title = page.read(tabs[number - 1], NAME)[:80]
        if closing:
            return page.close(root, tabs, tabs[number - 1]), title
        done = page.select(tabs[number - 1])
        user = pc._user()
        if user.IsIconic(window):
            user.ShowWindowAsync(window, 9)
        user.SetForegroundWindow(window)
        return done, title
    return _with_tabs(work, screen=screen) or (False, 'No tab with this number')


def close_youtube(screen=None):
    """Closes one YouTube tab, of the browser on this screen: the one in use if it is YouTube, else the first from the left."""
    def work(page, _window, root, tabs):
        pages = [tab for tab in tabs if YOUTUBE.search(page.read(tab, NAME))]
        if not pages:
            return None
        tab = next((one for one in pages if page.read(one, SELECTED)), pages[0])
        return page.close(root, tabs, tab), 'YouTube: closed'
    return _with_tabs(work, screen=screen) or (False, 'No YouTube tab')


# ---------- volume of the YouTube player ----------
SLIDER, VALUE, FOCUSED = 50015, 30047, 30008
HOME, UP, DOWN = 0x24, 0x26, 0x28
STEP = 5  # one press of an arrow on the volume bar of YouTube


def _until(test, seconds):
    end = time.monotonic() + seconds
    while not test():
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


def _seen(window):
    """Is a part of this window visible? Looked at in 49 places."""
    user, place = ctypes.WinDLL('user32'), wintypes.RECT()
    user.WindowFromPoint.argtypes, user.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    user.GetAncestor.argtypes, user.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    if user.IsIconic(wintypes.HWND(window)) or not user.GetWindowRect(wintypes.HWND(window), ctypes.byref(place)):
        return False
    wide, high = place.right - place.left, place.bottom - place.top
    return any(user.GetAncestor(user.WindowFromPoint(wintypes.POINT(place.left + wide * x // 8, place.top + high * y // 8)), 2) == window
               for x in range(1, 8) for y in range(1, 8))


def _page_of(window):
    """What receives the keys of the web page; None when the page is minimized or fully covered."""
    if is_firefox(window):
        return window if _seen(window) else None
    user, found = ctypes.WinDLL('user32'), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(child, _):
        name = ctypes.create_unicode_buffer(80)
        user.GetClassNameW(wintypes.HWND(child), name, 80)
        if name.value == 'Chrome_RenderWidgetHostHWND' and user.IsWindowVisible(wintypes.HWND(child)):
            found.append(child)
        return True
    user.EnumChildWindows(wintypes.HWND(window), visit, 0)
    return found[0] if found else None


MUTED = re.compile(r'(?:ré)?activer|rétablir|unmute|ミュート(?:を)?解除', re.I)  # at the start: the button offers to put the sound back


def _loudspeaker(page, root):
    """(button of the player, is it muted?)"""
    buttons = page.inside(root, BUTTON, 'ytp-volume-icon') or page.inside(root, BUTTON, 'ytp-mute-button')
    pc._release(*buttons[1:])
    return (buttons[0], lambda: bool(MUTED.match(page.read(buttons[0], NAME)))) if buttons else (None, None)


def youtube_volume(wanted=None, change=0):
    """Moves the volume bar of the YouTube player itself, as its own keyboard arrows do. Windows keeps its volume.
    wanted: 0 to 100, or change: 10 louder, -10 quieter."""
    from youtube import windows
    user, hidden = pc._user(), False
    with Strip() as page:
        for window, _title in windows():
            target, root, bars, before = _page_of(window), ctypes.c_void_p(), [], ctypes.c_void_p()
            front = user.GetForegroundWindow()
            if user.IsIconic(window) or not target:  # never the sound of something that is not seen
                hidden = True
                continue
            try:
                pc._call(page.automation, 6, window, ctypes.byref(root), types=(wintypes.HWND, page.out))
                bars = page.inside(root, SLIDER, 'ytp-volume-panel')
                if not bars:
                    continue
                bar = bars[0]

                def level():
                    value = _Variant()
                    pc._call(bar, 10, VALUE, ctypes.byref(value), types=(ctypes.c_int, ctypes.c_void_p))
                    return round(ctypes.c_double.from_buffer_copy(ctypes.c_longlong(value.number)).value) if value.kind == 5 else -1

                def keys(key, times):
                    for _ in range(times):
                        user.PostMessageW(target, 0x100, key, 1)
                        user.PostMessageW(target, 0x101, key, 0xC0000001)
                try:
                    pc._call(page.automation, 8, ctypes.byref(before), types=(page.out,))  # what has the keyboard now
                except OSError:
                    pass
                if change > 0 or wanted:  # louder means that it is heard: the arrows do not do it
                    button, muted = _loudspeaker(page, root)
                    if button is not None:
                        if muted():
                            page.press(button)
                            _until(lambda: not muted(), 1)
                        pc._release(button)
                for _ in range(4):  # the focus of the command before may still be on its way back
                    pc._call(bar, 3)
                    if _until(lambda: page.read(bar, FOCUSED), 0.25):
                        break
                else:
                    return False, 'YouTube does not answer'
                if wanted is None:
                    wanted = min(100, max(0, (level() + change + STEP // 2) // STEP * STEP))
                for _attempt in range(3):
                    now = level()
                    if now == wanted:
                        break
                    if now % STEP:  # set with the mouse: back to a round number, by the quiet side
                        keys(HOME, 1)
                        if not _until(lambda: level() == 0, 0.5):
                            continue
                        now = 0
                    keys(UP if wanted > now else DOWN, abs(wanted - now) // STEP)
                    _until(lambda: level() == wanted, 0.7)
                return level() == wanted, f'YouTube: {level()} %'
            finally:
                if before:
                    try:
                        pc._call(before, 3)  # the keyboard goes back where it was
                    except OSError:
                        pass
                if front and front != user.GetForegroundWindow():
                    user.SetForegroundWindow(front)
                pc._release(*bars, root, before)
    return False, 'YouTube is not on the screen' if hidden else 'No YouTube video open'


NEXT = re.compile(r'(?:page |la page )?suivante?|next(?: page)?|older posts?|articles plus anciens|次へ|次のページ|次', re.I)
ARROWS = re.compile(r'[\s»›>→]+')
PAGE = re.compile(r'(?:page )?(\d{1,4})', re.I)


def _is_next(name):
    return bool(NEXT.fullmatch(ARROWS.sub(' ', name).strip()) or ARROWS.fullmatch(name) and name.strip())


def _numbers(page, window):
    """Page numbers at the bottom of a list: ({number: address}, the « next » link of the same row, is it on screen?).
    Other numbers of the page (episodes, votes...) are in no row like « 1 2 3 4 5 » or « 2 3 » »."""
    from youtube import LINK
    shown, links = page.web_page(window), []
    if shown is None:
        return {}, None, False

    def visit(name, address, _press, item):
        name = ' '.join(name.split())
        number = PAGE.fullmatch(name)
        if number or _is_next(name):
            place = page.rectangle(item)
            links.append((place.top + place.bottom, place.left, int(number[1]) if number else None, address, page.on_screen(item, shown)))
        return False
    page.each(window, LINK, visit)
    best = ({}, None, False)
    for row in {one[0] for one in links}:
        line = sorted(one for one in links if abs(one[0] - row) <= 16)
        line.sort(key=lambda one: one[1])
        numbers = [one for one in line if one[2] is not None]
        order = [one[2] for one in numbers]
        after = next((one for one in line if one[2] is None), None)
        rising = order == sorted(set(order))
        if rising and (len(order) >= 3 or order and after) and len(order) >= len(best[0]):
            best = {one[2]: one[3] for one in numbers}, after and after[3], any(one[4] for one in line)
    if best[0]:
        return best
    after = next((one for one in links if one[2] is None and one[4]), None)  # only « next », without numbers
    return {}, after and after[3], bool(after)


def _press_link(page, window, address, number=None):
    from youtube import LINK

    def wanted(name, link, press, _item):
        name = ' '.join(name.split())
        same = PAGE.fullmatch(name) and int(PAGE.fullmatch(name)[1]) == number if number is not None else _is_next(name)
        return link == address and same and press()
    return page.each(window, LINK, wanted)


def _address_of(numbers, wanted):
    """Address of a page that is not in the row: « .../page/2/ » and « .../page/3/ » tell how « .../page/40/ » is written."""
    known = sorted(numbers.items())
    for (a, first), (b, second) in zip(known, known[1:]):
        for place in re.finditer(r'(?<!\d)' + str(a) + r'(?!\d)', first):
            if first[:place.start()] + str(b) + first[place.end():] == second:
                return first[:place.start()] + str(wanted) + first[place.end():]
    return None


def page_number(wanted):
    """Opens the page with this number in a list of several pages."""
    if wanted is None:
        return False, 'Say the number of the page'

    def work(page, window, root, _tabs):
        numbers, _after, _shown = _wait(lambda: (lambda found: found if found[0] else None)(_numbers(page, window)), 1) or ({}, None, False)
        if wanted in numbers:
            return _press_link(page, window, numbers[wanted], wanted), f'Page {wanted}'
        address = _address_of(numbers, wanted)
        if address is None:
            return False, 'No page with this number here'
        return page.go(window, root, address), f'Page {wanted}'
    return _with_tabs(work) or (False, 'No page with this number here')


def page_after():
    """At the bottom of a list, its « next » link; elsewhere the arrow of the browser, once one has gone back."""
    def work(page, window, _root, _tabs):
        _known, after, shown = _numbers(page, window)
        if after and shown:
            return _press_link(page, window, after), 'Next page'
        done = page_before(forward=True)
        return (_press_link(page, window, after), 'Next page') if not done[0] and after else done
    return _with_tabs(work) or (False, 'No browser is open')


def page_before(forward=False):
    """The arrows left of the address, in the browser used last."""
    def work(page, window, root, _tabs):
        if page.firefox:
            arrows = page.inside(root, BUTTON, 'back-button') + page.inside(root, BUTTON, 'forward-button')
        else:
            arrows = page.inside(root, BUTTON, 'BackForwardButton')  # back, then forward
        try:
            if len(arrows) != 2:
                return None
            if not page.read(arrows[forward], 30010):  # greyed out
                return False, 'No page on this side'
            said = 'Next page' if forward else 'Previous page'
            if page.firefox:  # its arrows cannot be pressed: the « back » key of keyboards and mice
                return bool(pc._user().PostMessageW(window, 0x319, window, (2 if forward else 1) << 16)), said
            return page.press(arrows[forward]), said
        finally:
            pc._release(*arrows)
    return _with_tabs(work) or (False, 'No browser is open')


def _fills_screen(window):
    class Monitor(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('whole', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
    user, place, screen = ctypes.WinDLL('user32'), wintypes.RECT(), Monitor(size=ctypes.sizeof(Monitor))
    user.MonitorFromWindow.restype, user.MonitorFromWindow.argtypes = ctypes.c_void_p, [wintypes.HWND, wintypes.DWORD]
    user.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user.GetWindowRect(wintypes.HWND(window), ctypes.byref(place))
    user.GetMonitorInfoW(user.MonitorFromWindow(window, 2), ctypes.byref(screen))
    whole = screen.whole
    return (place.left, place.top, place.right, place.bottom) == (whole.left, whole.top, whole.right, whole.bottom)


def youtube_full(full):
    """Full screen with the button of the YouTube player; back with Escape."""
    from youtube import windows
    user = pc._user()
    pages = windows()
    if not full:
        window = next((one for one, _title in pages if _fills_screen(one)), None)
        if window is None:
            return False, 'YouTube is not in full screen'
        target = _page_of(window) or window
        user.PostMessageW(target, 0x100, 0x1B, 1)
        user.PostMessageW(target, 0x101, 0x1B, 0xC0000001)
        return _until(lambda: not _fills_screen(window), 2), 'YouTube: normal size'
    with Strip() as page:
        for window, _title in pages:
            if _fills_screen(window):
                return True, 'YouTube: full screen'
            root = ctypes.c_void_p()
            try:
                if user.IsIconic(window):
                    user.ShowWindowAsync(window, 9)
                user.SetForegroundWindow(window)
                pc._call(page.automation, 6, window, ctypes.byref(root), types=(wintypes.HWND, page.out))
                if page.push(root, 'ytp-fullscreen-button'):
                    return _until(lambda: _fills_screen(window), 2), 'YouTube: full screen'
            finally:
                pc._release(root)
    return False, 'No YouTube video open'


# ---------- pages ----------
def open_page(url, site):
    """In the tab that already shows this site, if there is one; else in a new tab, and the log says why."""
    why = []

    def work(page, window, root, tabs):
        names = [page.read(tab, NAME) for tab in tabs]
        pages = [tab for tab, name in zip(tabs, names) if site.search(name)]
        if not pages:
            why.append(f'{pc.program_of(window)} : no tab of this site among {[name[:50] for name in names[:12]]}')
            return None
        tab = next((one for one in pages if page.read(one, SELECTED)), pages[0])
        if not page.read(tab, SELECTED):
            page.select(tab)
            _until(lambda: page.read(tab, SELECTED), 1)
        pc.bring_to_front(window)
        if page.go(window, root, url):
            return (True,)
        front = pc._user().GetForegroundWindow() == window
        why.append(f'{pc.program_of(window)} : tab found, but the address bar did not take the address (browser in front: {"yes" if front else "no"})')
        return None
    done = _with_tabs(work)
    if not (done and done[0]):
        logging.info('New tab opened for %s: %s', url, ' ; '.join(why) or (done[1] if done else 'no browser'))
        webbrowser.open(url)
    return True


def new_youtube(screen=None):
    """One more tab on YouTube, as many times as wanted; in the browser on this screen when one is given."""
    from youtube import SITE

    def work(page, window, root, tabs):
        if not tabs:
            return None
        pc.bring_to_front(window)
        return (page.new_tab(root) and page.go(window, root, SITE)), 'YouTube: new tab'
    done = _with_tabs(work, screen=screen)
    if done and done[0] or screen is not None:  # never a browser on another screen
        return done or (False, f'No browser on screen {screen}')
    webbrowser.open(SITE)
    return True, 'YouTube: new tab'


def new(screen=None):
    def work(page, window, root, tabs):
        if not tabs:
            return None
        pc.bring_to_front(window)
        return page.new_tab(root), 'New tab'
    done = _with_tabs(work, screen=screen)
    if screen is not None:  # never a browser on another screen
        return done or (False, f'No browser on screen {screen}')
    return done if done and done[0] else pc.application('open', CHROME)


# ---------- Google ----------
SECTIONS = {'ai': '&udm=50', 'all': '', 'images': '&udm=2', 'videos': '&udm=7', 'news': '&tbm=nws', 'shorts': '&udm=39', 'web': '&udm=14', 'products': '&udm=28'}


def google(words):
    words = ' '.join(words.strip(' .…,?!').split())[:300]
    return open_page('https://www.google.com/search?q=' + quote_plus(words), GOOGLE), 'Google: ' + words


def _wait(read, seconds=5):
    """What read() finds: the page may still be loading, and a browser only describes it once somebody asks."""
    end = time.monotonic() + seconds
    while True:
        found = read()
        if found or time.monotonic() > end:
            return found
        time.sleep(0.1)


def _result(address):
    """Is this link a result, and not a button of Google itself or an ad?"""
    parts = urlsplit(address)
    own = re.search(r'(?:^|\.)(?:google\.[a-z.]+|googleadservices\.com|gstatic\.com)$', parts.hostname or '')
    return parts.scheme in ('http', 'https') and (not own or parts.path in ('/goto', '/url'))  # Google may send through its own address


def google_results(page, window):
    """Results on screen now, in reading order: [(address, title, site...)]."""
    from youtube import LINK
    shown, found = page.web_page(window), {}
    if shown is None:
        return []

    def wanted(name, address, _press, item):
        name = ' '.join(name.split())
        if len(name) > 2 and _result(address) and page.on_screen(item, shown) and len(name) > len(found.get(address, '')):
            found[address] = name
        return False
    page.each(window, LINK, wanted)
    return list(found.items())


def google_open(words):
    """Opens the result on screen whose title or site has these words."""
    from youtube import LINK, closest

    def work(page, window, root, tabs):
        if not any(page.read(tab, SELECTED) and GOOGLE.search(page.read(tab, NAME)) for tab in tabs):
            return None
        results = _wait(lambda: google_results(page, window))
        number = closest(words, [name for _address, name in results])
        if number is None:
            return False, 'No result on screen with these words'
        address, name = results[number]
        return page.each(window, LINK, lambda _name, link, press, _item: link == address and press()), name[:80]
    return _with_tabs(work) or (False, 'Show a Google search first')


def _links(page, window):
    """Links on screen now, with their words: [(address, words)]."""
    from youtube import LINK
    shown, found = page.web_page(window), []
    if shown is None:
        return found

    def wanted(name, address, _press, item):
        name = ' '.join(name.split())
        if len(name) > 1 and page.on_screen(item, shown):
            found.append((address, name))
        return False
    page.each(window, LINK, wanted)
    return found


def link(words, browser):
    """Opens the link on screen that has these words, on any site of this browser."""
    from youtube import LINK, closest

    def work(page, window, _root, _tabs):
        shown = _wait(lambda: _links(page, window))
        number = closest(words, [name for _address, name in shown])
        if number is None:
            return False, 'No link on screen with these words'
        chosen = shown[number]
        return page.each(window, LINK, lambda name, address, press, _item: (address, ' '.join(name.split())) == chosen and press()), chosen[1][:80]
    return _with_tabs(work, browser) or (False, 'No link on screen with these words')


def favorite(words):
    """Opens a site of the favorites bar of the browser used last, in the tab in use, as a click on the bar does."""
    import favorites
    from youtube import closest

    def find(firefox):
        known = favorites.bar(firefox)
        sites = [re.sub(r'^www\.|\.[a-z]+$', '', urlsplit(address).hostname or '').replace('.', ' ') for _name, address in known]
        number = closest(words, [name + ' ' + site for (name, _address), site in zip(known, sites)])
        return None if number is None else known[number]

    def work(page, window, root, tabs):
        if not tabs:
            return None
        chosen = find(page.firefox)
        if chosen is None:
            return False, 'No favorite with these words'
        pc.bring_to_front(window)
        return page.go(window, root, chosen[1]), chosen[0][:80]
    if browsers():
        return _with_tabs(work) or (False, 'No favorite with these words')
    chosen = find(False)
    if chosen is None:
        return False, 'No favorite with these words'
    webbrowser.open(chosen[1])
    return True, chosen[0][:80]


def google_section(section):
    """Same search, other tab of Google."""
    def work(page, window, root, tabs):
        for tab in sorted(tabs, key=lambda one: not page.read(one, SELECTED)):
            if not GOOGLE.search(page.read(tab, NAME)):
                continue
            if not page.read(tab, SELECTED):
                page.select(tab)
                _until(lambda: page.read(tab, SELECTED), 1)
            bar, shown = page.address(root)
            pc._release(bar)
            words = re.search(r'google\.[a-z.]+/(?:search|ai)\?(?:.*&)?q=([^&#]+)', shown)
            if words:
                pc.bring_to_front(window)
                return page.go(window, root, 'https://www.google.com/search?q=' + words[1] + SECTIONS[section]), 'Google'
        return None
    end = time.monotonic() + 1.5  # the page of the command before may still be loading: neither its title nor its address yet
    while True:
        done = _with_tabs(work)
        if done or time.monotonic() > end:
            return done or (False, 'No Google search open')
        time.sleep(0.1)


# ---------- scrolling ----------
def scroll(where):
    """Two thirds of what is seen, or the top, in the browser used last."""
    def work(page, window, root, _tabs):
        if pc._user().IsIconic(window):
            return None
        if page.firefox:  # no scrolling through the accessibility there: the wheel, in the middle of the page
            shown = page.web_page(window)
            if shown is None:
                return None
            notches = max(1, round((shown.bottom - shown.top) * 2 / 3 / NOTCH))
            turn = 32000 if where == 'top' else 120 * notches * (-1 if where == 'down' else 1)
            x, y = (shown.left + shown.right) // 2, (shown.top + shown.bottom) // 2
            pc._user().PostMessageW(window, 0x20A, (turn & 0xffff) << 16, (y & 0xffff) << 16 | x & 0xffff)
            return True, 'Page: ' + where
        rule, found, count = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int()
        pc._call(page.automation, 23, 30003, _Variant(kind=3, number=50030), ctypes.byref(rule), types=(ctypes.c_int, _Variant, page.out))
        pc._call(root, 6, 4, rule, ctypes.byref(found), types=(ctypes.c_int, ctypes.c_void_p, page.out))
        try:
            pc._call(found, 3, ctypes.byref(count), types=(ctypes.POINTER(ctypes.c_int),))
            for index in range(count.value):
                document, bars = ctypes.c_void_p(), None
                pc._call(found, 4, index, ctypes.byref(document), types=(ctypes.c_int, page.out))
                try:
                    bars = page.pattern(document, 10004, '88F4D42A-E881-459D-A77C-73BBBB7E02DC')
                    if bars is None:
                        continue
                    at, seen = ctypes.c_double(), ctypes.c_double()
                    pc._call(bars, 6, ctypes.byref(at), types=(ctypes.POINTER(ctypes.c_double),))
                    pc._call(bars, 8, ctypes.byref(seen), types=(ctypes.POINTER(ctypes.c_double),))
                    if at.value < 0 or seen.value >= 100:
                        continue  # nothing to scroll here
                    step = seen.value * 2 / 3 / (100 - seen.value) * 100
                    goal = 0.0 if where == 'top' else min(100.0, max(0.0, at.value + (step if where == 'down' else -step)))
                    pc._call(bars, 4, -1.0, goal, types=(ctypes.c_double, ctypes.c_double))

                    def arrived():
                        pc._call(bars, 6, ctypes.byref(at), types=(ctypes.POINTER(ctypes.c_double),))
                        return abs(at.value - goal) < step / 4
                    if not _until(arrived, 0.5):  # the page was still moving from the command before
                        pc._call(bars, 4, -1.0, goal, types=(ctypes.c_double, ctypes.c_double))
                    return True, 'Page: ' + where
                except OSError:
                    continue
                finally:
                    pc._release(bars, document)
        finally:
            pc._release(found, rule)
        return None
    return _with_tabs(work) or (False, 'This page does not scroll')


TURN_ON = re.compile(r'activer|turn on|connect(?:er)?|有効', re.I)
TURN_OFF = re.compile(r'désactiver|turn off|disconnect|déconnecter|無効', re.I)


def vpn():
    """The VPN of Firefox, with its own button and the « Activer » of its panel, as a click would do."""
    def work(page, window, root, _tabs):
        buttons = page.inside(root, BUTTON, 'ipprotection-button')
        try:
            if not buttons:
                return False, 'No VPN button in Firefox'
            if not page.press(buttons[0]):
                return False, 'Firefox does not answer'

            def switch():
                found = page.inside(root, BUTTON, None)
                names = [(one, page.read(one, NAME) or '') for one in found]
                chosen = next(((one, name) for one, name in names if TURN_OFF.fullmatch(name.strip()) or TURN_ON.fullmatch(name.strip())), None)
                pc._release(*(one for one in found if not chosen or one is not chosen[0]))
                return chosen
            chosen = _until(lambda: switch(), 2) and switch()
            if not chosen:
                page.press(buttons[0])  # the panel is closed again
                if not _until(lambda: not page.inside(root, 50020, 'vpn-title'), 1):
                    page.click(buttons[0])
                return False, 'Sign in to the VPN of Firefox once, by hand'
            button, name = chosen
            try:
                if TURN_OFF.fullmatch(name.strip()):
                    page.press(buttons[0])
                    return True, 'VPN: already on'
                return page.press(button), 'VPN: on'
            finally:
                pc._release(button)
        finally:
            pc._release(*buttons)
    return _with_tabs(work, FIREFOX) or (False, 'Firefox is not open')


def run(action, value):
    """Commands of the panel about the browser: (done, short sentence)."""
    import youtube
    group, _, what = action.partition('.')
    if group == 'page':
        return scroll(what)
    if group == 'google':
        return google(value) if what == 'search' else google_open(value) if what == 'open' else google_section(what)
    if group == 'link':
        return link(value, FIREFOX if what == 'firefox' else CHROME)
    if action == 'vpn.on':
        return vpn()
    if group == 'favorite':
        return favorite(value)
    if action in ('tab.show_on', 'tab.close_on'):  # « 2:3 »: the tab, then the screen
        tab, _, screen = str(value).partition(':')
        return use(int(tab), closing=action == 'tab.close_on', screen=int(screen))
    return {'tab.new': new, 'tab.new_on': lambda: new(int(value)), 'tab.show': lambda: use(int(value), closing=False), 'tab.close': lambda: use(int(value), closing=True),
            'youtube.open': youtube.open_site, 'youtube.new': lambda: new_youtube(int(value)), 'youtube.search': lambda: youtube.search(value), 'youtube.video': lambda: youtube.choose(value),
            'youtube.skip': youtube.skip_ad, 'youtube.close': lambda: close_youtube(int(value)),
            'youtube.playlist': youtube_playlist, 'youtube.full': lambda: youtube_full(True),
            'web.back': page_before, 'web.forward': page_after, 'web.number': lambda: page_number(value if isinstance(value, int) else None)}[action]()


FOLDED, UNFOLDED = re.compile(r'(?:développer|expand|afficher la playlist|展開)\b.*', re.I), re.compile(r'(?:réduire|collapse|折りたたむ)\b.*', re.I)


def youtube_playlist():
    """Unfolds the playlist beside the video, with its own arrow."""
    from youtube import windows
    with Strip() as page:
        for window, _title in windows():
            root, arrows = page.root(window), []
            try:
                arrows = page.inside(root, BUTTON, 'yt-icon-button')
                names = [page.read(one, NAME) for one in arrows]
                for arrow, name in zip(arrows, names):
                    if FOLDED.fullmatch(name):
                        return page.press(arrow), 'YouTube: playlist'
                if any(UNFOLDED.fullmatch(name) for name in names):
                    return True, 'YouTube: playlist'
            finally:
                pc._release(*arrows, root)
    return False, 'No folded playlist on YouTube'
