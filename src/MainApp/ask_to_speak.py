"""“Excuse me, may I?”: people talk among themselves and the Arbiter says that Mio could help.

She waits for a silence, calls the person (sentence editable with the others, MainApp/reponse_auto/demander_parole), then says
nothing more. Once the person answers, the model gets what was said, understands the answer and chooses: she speaks now, she waits
([WAIT 0h10]: this program runs the timer and gives her the floor when it ends) or she drops it. A new sentence before the silence replaces the idea: she never cuts anybody off.

Urgent: the reason follows the call at once, without waiting to be asked (a danger heard, a timer, a permission she needs)."""

from collections import deque
import re

from context_budget import estimate, local_profile

SILENCE_SECONDS = 3   # nobody speaks: she may call
REST_SECONDS = 60     # after a call, she does not call again before this time
TOO_OLD_SECONDS = 30  # the subject has passed
ANSWER_SECONDS = 30   # the first sentence of the called person after the call answers her
ROOM_SENTENCES = 6    # what was said before the call, given back with it
ROOM = 'Said in the room just before:\n{room}\n'
CALL_ANSWER = ('{name} then said: "{heard}". You asked to speak about it ({call}), and {name} now answers you. Understand that answer and choose:\n'
               '- They accept: give your reply to that sentence now, directly, without asking to speak again.\n'
               '- They ask you to wait: write only [WAIT 0h10], with the hours and minutes they ask for ([WAIT 0h05] if they give no time). '
               'The program starts the timer and gives you the floor when it ends.\n'
               '- They refuse: write only [SILENCE].\n'
               'Do not mention this note.')
TIMER_RETURN = ('{name} then said: "{heard}". You asked to speak about it and {name} asked you to wait {delay}. The timer you started has just ended: '
                'give your reply to that sentence now, directly, without asking to speak again. Do not mention this note. '
                'This turn comes from the program, not from {name}.')

URGENT = ('Internal event: {name} has just said: "{heard}". This may be urgent, so you have just called {name} aloud ({call}). Say now, in one or two '
          'short sentences, what is urgent and what to do first. Do not call again and do not mention this event. '
          'This turn comes from the program, not from {name}.')


WAIT_TAG = re.compile(r'^\s*\[\s*WAIT\b([^\]]*)\]', re.I)
WAIT_TIME = re.compile(r'\s*:?\s*(?:(\d{1,2})\s*h(?:ours?)?)?\s*(?:(\d{1,3})\s*(?:m|min|minutes?)?)?\s*', re.I)
WAIT_MINUTES = 5  # [WAIT] without a number


# What Mio can answer from what she knows. “Where is the tape?” is not: nobody needs her for that.
KNOWLEDGE = re.compile(r"\b(?:recettes?|comment (?:on |faire|ça|fait|tu fais|marche)|c'est quoi|qu'est[- ]ce que c'est|ça veut dire quoi|que veut dire|pourquoi|"
                       r"combien (?:de temps|ça|il faut|font|fait)|(?:tu|vous|quelqu'un) (?:connais|connaissez|connaît|sais|savez|sait)|connais[- ]tu|sais[- ]tu|"
                       r"(?:quel|quelle|quels|quelles) (?:est|sont|était)|une idée|des idées|trouver? une? (?:idée|recette|solution)|"
                       r"recipe|how (?:do|to|does|many|much|long)|what (?:is|does|are)|why|do you know|any idea)\b"
                       r"|レシピ|作り方|どうやって|って何|なぜ|どうして|知ってる|知っていますか", re.I)


def knowledge(text):
    """Somebody asks somebody else for something Mio may know."""
    return len(text.split()) >= 4 and KNOWLEDGE.search(text) is not None or bool(re.search('[\u3040-\u30ff]', text) and KNOWLEDGE.search(text))


def wait_seconds(reply):
    """Seconds of the [WAIT 0h10] that opens a reply; None without this tag, 0 when its time cannot be read."""
    tag = WAIT_TAG.match(reply or '')
    if not tag:
        return None
    time_asked = WAIT_TIME.fullmatch(tag[1])
    if not time_asked:
        return 0
    if time_asked[1] is None and time_asked[2] is None:
        return WAIT_MINUTES * 60
    return int(time_asked[1] or 0) * 3600 + int(time_asked[2] or 0) * 60


def note(template, field, room, heard, **values):
    """The note given to the model, within its own ceiling (context_allocations.json, current_message_fields):
    the oldest sentences of the room leave first; the sentence that made her call always stays."""
    maximum = local_profile()['current_message_fields'][field]
    room = list(room)
    while True:
        text = (ROOM.format(room='\n'.join(room)) if room else '') + template.format(heard=heard, **values)
        if estimate(text) <= maximum:
            return text
        if room:
            room.pop(0)
        elif len(heard) > 20:
            heard = '… ' + heard[12:]  # very long sentence: its end is kept
        else:
            return text


class AskToSpeak:
    def __init__(self, forget_seconds=600):
        self.idea, self.last_call, self.called = None, float('-inf'), ''
        self.call, self.later = None, None  # the call waiting for an answer; the timer, with its end
        self.room, self.forget_seconds, self.last_sentence = deque(maxlen=ROOM_SENTENCES + 1), forget_seconds, float('-inf')

    def listen(self, names, text, now):
        """Every sentence heard in the room, answered or not."""
        self.last_sentence = now
        self.room.append((now, (' / '.join(names) or 'Unknown voice') + ': ' + ' '.join(text.split())[-300:]))

    def heard(self, useful, name, main_user, text, now, urgent=False):
        """Every sentence people say to each other; useful: the Arbiter thinks that Mio has something to add."""
        wanted = useful and name and (urgent or now - self.last_call >= REST_SECONDS)
        self.idea = (name, main_user, ' '.join(text.split())[-300:], now, urgent) if wanted else None

    def answers(self, name, text, now):
        """The note for the first sentence of the person she has just called; '' for any other sentence."""
        if not name or name != self.called:
            return ''
        self.called = ''
        if now - self.last_call > ANSWER_SECONDS:
            return ''
        return note(CALL_ANSWER, 'call_answer', self.call['room'], self.call['heard'], name=name, call=self.call['words'])

    def said(self, name, heard, words, now):
        """She has just called this person."""
        room = [line for when, line in self.room if now - when <= self.forget_seconds]
        for index in range(len(room) - 1, -1, -1):
            if room[index].endswith(heard):
                room = room[:index]  # this sentence has its own place in the note
                break
        self.called, self.call = name, {'name': name, 'heard': heard, 'words': words, 'room': room[-ROOM_SENTENCES:]}

    @property
    def subject(self):
        """The sentence she called for: what her memories are searched with."""
        return self.call['heard'] if self.call else ''

    def wait(self, seconds, now):
        """The model asked for the timer: the floor comes back to her when it ends."""
        if self.call and seconds > 0:
            self.later = (now + seconds, seconds, self.call)
        return self.later is not None

    def timer_ended(self, now, *, active, busy):
        """(name, note, sentence) once the timer has ended and nobody speaks, else None."""
        if self.later is None or now < self.later[0] or not active or busy or now - self.last_sentence < SILENCE_SECONDS:
            return None
        (_end, seconds, call), self.later, self.last_call = self.later, None, now
        hours, minutes = divmod(seconds // 60, 60)
        delay = ' '.join(filter(None, (f'{hours} h' if hours else '', f'{minutes} min' if minutes else '')))
        return call['name'], note(TIMER_RETURN, 'timer_return', call['room'], call['heard'], name=call['name'], delay=delay), call['heard']

    def cancel(self):
        self.idea, self.called, self.later = None, '', None

    def due(self, now, *, active, busy):
        """(name, True for the main user, their words, urgent) once there is a silence, else None. Urgent: as soon as nobody speaks."""
        if self.idea is None:
            return None
        name, main_user, text, said_at, urgent = self.idea
        if not active or now - said_at > TOO_OLD_SECONDS:
            self.idea = None
            return None
        if busy or not urgent and now - said_at < SILENCE_SECONDS:
            return None
        self.idea, self.last_call = None, now
        return name, main_user, text, urgent
