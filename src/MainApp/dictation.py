"""« zone de texte », « recherche youtube »… said alone: the command opens at once and waits for its words, the next sentence.

Until that sentence is finished, no word is a command except « stop ». Nothing is sent to Mio.
Every method is called with the state lock of MainApp."""
START_SECONDS = 10  # to begin speaking; the end of the sentence is the usual silence


class Dictation:
    def __init__(self, show):
        """show(stage, text): stages open, live, end."""
        self.show = show
        self.action = self.key = None  # command waiting, and its key words as they were said
        self.phrase = self.until = None  # sentence being dictated; time limit to begin it
        self.seen, self.asleep = 0.0, False

    @property
    def active(self):
        return self.until is not None

    def open(self, now, action, key, asleep=False):
        self.action, self.key = action, key
        self.phrase, self.until, self.seen, self.asleep = None, now + START_SECONDS, now, asleep
        self.show('open', '')

    def begin(self, phrase):
        if self.active and self.phrase is None and not self.asleep:
            self.phrase = phrase

    def owns(self, phrase):
        return self.active and self.phrase == phrase

    def lost(self, phrase, now):
        """The sentence was not kept: the box waits again."""
        if self.owns(phrase):
            self.phrase, self.until = None, now + START_SECONDS

    def live(self, text):
        self.show('live', text)

    def end(self, text=''):
        if self.active:
            self.phrase = self.until = None
            self.show('end', text)

    def check(self, now):
        """Called often while Mio listens: the time she spends talking is not counted."""
        if not self.active:
            return
        if now - self.seen > 1:
            self.until += now - self.seen
        self.seen = now
        if self.phrase is None and not self.asleep and now > self.until:
            self.end()
