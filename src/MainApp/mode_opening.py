"""Child and second modes: Mio draws the attention of the person she has just recognized, then lets the Arbiter decide.

First try when the person is heard, one second try after a random time if nothing came of it, then nothing more until the person
has been away from this for an hour. As soon as the person talks to her, the dialogue is open and the tries are over."""
import random

AGAIN_SECONDS = 3600       # same rule as the arrival sentence of a mode: at most once an hour
SECOND_TRY = (20, 60)      # seconds after Mio has finished her first try, drawn at random
FIRST = ('Internal event: {name} has just been recognized and was talking to somebody else: "{heard}". Draw the attention of {name} and open '
         'the dialogue: say the name {name}, then one or two short, lively sentences in your personality that make {name} want to answer you. '
         'You are talking to {name} and to nobody else. This turn comes from the program, not from {name}.')
SECOND = ('Internal event: {name} is still here and has not answered your first try. Try once more in another way: one or two short sentences '
          'to {name}, with a question, a tease or something new, according to your personality. You are talking to {name} and to nobody else. '
          'This turn comes from the program, not from {name}.')


class ModeOpening:
    def __init__(self, uniform=random.uniform):
        self.uniform = uniform
        self.opened = {}     # mode -> time of the last first try
        self.waiting = None  # [mode, name, time of the second try or None while Mio still speaks]

    def is_new(self, mode, now):
        return mode is not None and now - self.opened.get(mode, float('-inf')) >= AGAIN_SECONDS

    def first_try(self, mode, name, heard, now):
        self.opened[mode], self.waiting = now, [mode, name, None]
        return FIRST.format(name=name, heard=' '.join(heard.split())[-300:])

    def talking(self, mode, now):
        """The person spoke to Mio: the dialogue is open, no more tries."""
        if self.is_new(mode, now):
            self.opened[mode] = now
        if self.waiting and self.waiting[0] == mode:
            self.waiting = None

    def cancel(self):
        self.waiting = None

    def second_try(self, now, *, active, busy, allowed):
        """(name, instruction) when it is time for the second try, else None. allowed(mode): the mode has not been stopped."""
        if self.waiting is None:
            return None
        mode, name, at = self.waiting
        if not active or not allowed(mode):
            self.waiting = None
            return None
        if busy:
            return None
        if at is None:
            self.waiting[2] = now + self.uniform(*SECOND_TRY)
            return None
        if now < at:
            return None
        self.waiting = None
        return name, SECOND.format(name=name)
