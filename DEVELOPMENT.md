# How Mio was developed

The [changelog](CHANGELOG.md) says what changed in each version, and the [engineering log](ENGINEERING-LOG.md) gives the model
tests, the trainings and the long searches in detail. This page says why: the choices, the problems met, how they
were solved, and above all how the direction given by a human corrected the habits of the AI that writes the code.

Yaban designs Mio, talks to her every day and decides. AI assistants write the code: GPT first, then Claude. Neither side could
have made her alone. The figures below were measured during development, on one computer with two graphics cards; they explain
decisions and are not a benchmark.

## The main lesson: understand the person before tuning the machine

Asked to improve a companion, an AI tends to answer with what it can count: milliseconds, tokens, thresholds, percentages in a
test. Again and again, the numbers were good and the conversation was not. The same correction came back in many forms: *look
at what the person is trying to do, then choose the technique.*

| What the AI did first | What Yaban asked instead | What it became |
| --- | --- | --- |
| Train a small classifier to decide who a sentence is for: 20 ms per answer, 97 to 99 % right in generated tests | Real sentences, checked one by one: only 78 of 97 were right. Let the model that follows the conversation decide | The model that answers also decides to answer, to ask or to stay silent |
| Lists of key words for "go ahead", "not now", "in ten minutes" | People say the same thing in a hundred ways: this is for the model to understand | The model receives what was said; the program only runs the timer |
| Word filters between the assistants, which refused clear requests | Conversation logic without lists of words | The model interprets, the program only checks what is allowed |
| Tell Mio that every sentence heard is for her, so that she always answers | A microphone hears a room, not a user | "The microphone picked up a voice", and who is speaking |
| Instructions in brackets, numbered lists and technical labels | Speak to the model as to a person, in natural sentences | Short instructions in plain prose |
| Sample replies to obtain a tone | She repeats them word for word | The tone is described, never written as an example |
| Shorten silences to answer faster | People stop to think in the middle of a sentence | A longer silence before a sentence is closed, and text shown while they speak |
| Make every wait as short as possible | People need time to think, to speak and to answer. This had to be repeated all through the project | Ten seconds to begin a dictated sentence, a slower voice, questions that wait |
| Raise thresholds to remove wrong detections | A tired voice or another language is still the same person | Thresholds follow the length of the sentence, and the best voice must be clearly ahead |
| Show every setting, with its technical name | Mio must be open to as many people as possible | Few pages, plain words, one button to go back to the original values |
| Stop when a service fails, to stay in a known state | She must never leave someone without an answer | She goes on without it and says what is missing |
| Compress the context to save tokens | Continuity is what makes a conversation | Recent chat and memories grow together with the context |

This does not mean that performance is useless. Waiting 30 seconds for a memory breaks a conversation as surely as a wrong
answer. Speed was worked on when a person felt the delay, not when a figure could be made smaller.

## Design choices

- **She can always be interrupted.** This was the first rule of the project. "Stop" acts while she speaks and what was stopped
  is forgotten.
- **A companion, not a form to fill.** She reacts to stories and remarks; she does not turn everything into a task and does not
  end each reply with a question.
- **Honest about what she is.** Her instructions say that she is a machine and a digital friend. She does not invent memories,
  actions or facts, and does not describe imaginary gestures.
- **The model understands, the program guarantees.** Meaning belongs to the language model. Anything that must be certain (a
  timer, a volume limit, a shutdown, who may speak to her) is ordinary code.
- **Private by default.** Memories, voices and settings stay on the computer. Memory and pictures reach an online model only
  after a clear choice.
- **One place for each setting.** What the page shows is what is saved and what the program reads.
- **Nobody in the code.** Names, people and personalities belong to the settings of each user.
- **Local or online, without preference.** The project began entirely local. Online models became an option because they
  understand a room full of people much better; the local way remains.

## The steps

### October 2026: a voice that answers

The first weeks built the chain: microphone, detection of speech, transcription, language model, voice.

- *Problem:* Mio heard herself. *Solution:* her own sound is removed from the microphone, and it is not sent to the
  transcription.
- *Problem:* the start or the end of sentences was cut. *Solution:* a few seconds of sound are kept in advance, and a dedicated
  detector decides when speech ends.
- *Problem:* "stop" waited for the transcription. *Solution:* a second, very light listener handles only the commands, at once.
- *Problem:* one answer used thousands of hidden "reasoning" tokens and contained nothing. *Solution:* reasoning switched off,
  conversation always served before the background work.
- *Problem:* recognized names were given to the model several times, so she repeated them in every reply. *Solution:* each fact
  is given once.
- *Problem:* she invented the time and the date. *Solution:* the real time is supplied discreetly with each message.

Family modes, recognition of people by voice and camera, the first long-term memory, GPT and Gemini as guests and the first
public source date from this month.

### November 2026: memory, personality and real conversations

- *Problem:* the assistants had to call each other through rules and filters that misread normal sentences. *Direction:* no
  lists of words; the human leads, the guest answers once under its own name. *Solution:* the models choose, the program checks
  the permission.
- *Problem:* wrong exchanges stored in memory came back as examples and repeated the mistake. *Solution:* they were removed, and
  what a model says is never proof of a fact.
- *Problem:* a summary written with her personality distorted the facts. *Solution:* summaries are written neutrally, by day
  first, from sentences that were heard well enough. The wording of the summary instruction was first proposed by the model
  that had to follow it, then tried.
- *Problem:* a stopped exchange could still be remembered. *Solution:* "stop" removes the whole exchange, question included.
- *Problem:* noise was transcribed as polite sentences ("thank you for watching"). *Solution:* a list the user can edit, with a
  confidence for each entry.
- *Problem:* actions between asterisks were read aloud. *Solution:* the instruction asks for spoken words only, and the reason
  for the filter is explained to her instead of only cutting her text.
- *Problem:* one part of the instructions could push out another. *Solution:* each block has its own fixed ceiling.

### Early December 2026: a character that lives

- *Problem:* 58 % of the replies of a local model began with the same words, and the character had almost disappeared (9 %).
  *Cause:* it imitated its own previous replies, and copied the examples of its instructions. *Solution:* no examples, a
  described tone, and varied beginnings.
- *Problem:* on a test bench built for the occasion, everything worked; in real use the wrong outfit was chosen. *Solution:* the
  real requests are replayed as they were sent. The same information written in another order went from 4 out of 10 to 12 out
  of 12.
- *Problem:* a question about last week took 31 seconds, another one 49. *Cause:* "yesterday" and "last week" were part of what
  was searched, so thousands of memories had to be computed again. *Solution:* they are prepared while she sleeps, without the
  relative date, and a question never waits for the rest.
- *Problem:* a larger context changed nothing in what she knew. *Solution:* recent chat and memories now grow with it.
- *Problem:* a photo was forgotten at the next message. *Solution:* she writes a short description of it for herself.

### Mid-December 2026: made for other people

Version 0.2 was the moment to leave the computer of its author.

- *Problem:* settings described in technical words. *Direction:* Mio must be accessible to as many people as possible.
  *Solution:* nearly 90 pages became 30; the fine settings left the screen, every page explains itself and can be restored.
- *Problem:* one missing service stopped everything. *Solution:* the chat names the part that failed and the page that corrects
  it. These messages never enter her memory.
- *Problem:* the voice changer was a separate program to install. *Solution:* it became part of the voice service, and a
  five-second sentence went from about 0.8 to 0.16 second.
- *Problem:* personal details could hide in instructions and examples. *Solution:* everything was read again, names come only
  from the settings, and a new installation starts with an empty memory.

### Late December 2026: a room, not a user

With the microphone open all day, the question was no longer "what was said?" but "was it said to me?".

1. Voices came first. A better recognition model was chosen on 80 voices, and most remaining failures came from samples recorded
   with another microphone; hence the recorder in the application.
2. The small trained classifier followed. It was fast, its tests were excellent, and in a real living room it stayed silent when
   spoken to. More data improved the tests, not the conversation. It was switched off; its code stays in the sources as a record.
3. The decision went to the model that answers. A capable online model did it at once; light and small local models made too
   many mistakes.
4. The instructions were read again as a person would read them: several of them still said that every sentence was for her.
   Removing this contradiction did more than any threshold.
5. She can now ask to speak, as a polite guest does, and the answer is understood in any wording.

[Voice commands for the PC](VOICE-COMMANDS.md) followed the opposite path. Local models with tools were tested, and almost all of them agreed to
throw away a whole user folder. Opening a window does not need a language model, so these commands are plain code. They too were shaped
by use: a command is said alone and not inside a sentence; the same words work for every application and every screen; the list
was thinned out because it had become hard to read; only what is dangerous asks for a yes.

### Late December 2026: voice commands shaped by daily use

The first list of commands worked. Using it all day showed what a test does not.

- *Problem:* the end of a command was cut from the next sentence, or the beginning of that sentence was lost. *Direction:* a
  strict order, one step after the other. *Solution:* the microphone is closed, the command is done, everything that keeps sound
  or words is emptied, and only then the microphone opens again.
- *Problem:* commands that wait for words had to be said in one breath. *Direction:* open the box at once, then leave people
  time to think. *Solution:* the key words are enough; ten seconds to begin, and "stop" cancels.
- *Problem:* adding an application meant finding its program file, which Windows hides for some of them. *Direction:* one method
  that works for every application. *Solution:* the list of the Start menu, with a search, and a clear message when an application
  is not installed.
- *Problem:* erasing a text also erased its pictures. *Direction:* what was not asked must not disappear. *Solution:* text and
  pictures are erased separately.
- *Problem:* a sentence dictated to another application opened its menu, and part of it went to the wrong place. *Cause:* the key
  used to bring a window in front. *Solution:* the menu is never opened, and nothing is typed or sent unless the cursor is in the
  message box.
- *Problem:* a word the listener did not know was heard as another command. *Solution:* each new sentence is tried with the real
  listener before it is supplied, and another word is chosen when needed.
- *Problem:* the same sentence could be given to two commands without a word. *Solution:* nothing is saved, both commands are
  named and their fields turn red.

### Late December 2026: accessible to as many people as possible

- *Problem:* explanations said how the program works. *Direction:* an explanation says what something is for, in everyday words.
  *Solution:* each section of the commands begins with its purpose and what it needs on the PC, each command with words to choose
  shows a sentence ready to be said, and the settings lost their technical terms.
- *Problem:* when the interface changed language, some words to say did not. *Direction:* Mio is an international application:
  English first, and a complete French version one click away. *Solution:* all the original words and texts follow the language,
  both ways.
- *Problem:* an update could replace a list its user had adapted. *Direction:* what people changed, renamed or removed belongs to
  them. *Solution:* only the original values never touched are updated, and a new sentence never takes the place of theirs.
- *Problem:* parts of the French interface were still in English. *Solution:* every text was read again in both languages, then
  the messages and the lists that had never asked for their translation were corrected.

## How it was debugged, and the decisions that made it work

Most faults were found by Yaban while living with Mio, not by a test. The work then followed the same path:

1. **Say what was seen, and when.** "It lost the beginning of my sentence, just after I said stop."
2. **Read the log of that moment.** What was heard, how sure the program was, what it decided, how long it took.
3. **Replay the moment** with the real code and the real request, until the fault appears again.
4. **Yaban decides how Mio must behave.** The log says what happened; it does not say what is right for the person speaking.
5. **Correct the cause,** then look for the same fault everywhere else.
6. **Try it in real use.** A correction is finished when the person who saw the fault no longer sees it.

| What was seen | What the logs or the replay showed | What Yaban decided |
| --- | --- | --- |
| "Stop" had to be shouted while Mio was talking | Never refused for its volume: her own voice mixed with the speaker's, and the voice check gave 0.26 to 0.40 when 0.35 was needed | Stopping her must always work: 0.20 is enough while she talks |
| Mio shut down in the middle of a conversation | "Shut down" heard in ordinary words, 95 % sure and with the right voice: no threshold could have helped | The sentence is checked a second time, then she asks before shutting down |
| The answer "yes" was often missed | The listener hears "OK" much better | The button and the question use "OK" |
| The sound of a command came back in the next sentence, then the beginning of that sentence was lost | Several places keep sound in advance, and each one was emptied at a different moment | One strict order: close the microphone, do the command, empty everything, open again. No other command before the end |
| Mio answered sentences meant for other people | A small classifier was right 97 to 99 % of the time in generated tests, 78 times out of 97 with real sentences | Switch it off. The model that follows the conversation decides |
| The wrong outfit was chosen, although the test bench was perfect | The bench did not send the same request as the application | Only real requests, replayed as they were sent, are proof |
| Mio became silent after "Let's see..." | The three dots were sent alone to the voice, which returned an empty sound. No reply had begun that way in 365, then 4 did in one day | A piece that fails never silences the rest of the reply |
| A wake sentence was refused although it was said correctly | The listener wrote it another way each time | The sentence is also accepted as the listener writes it |
| She could not describe a photo when another assistant asked her | She received only her last six messages, without her notes on the pictures | She reads her usual recent chat, and knows who is asking |
| A long silence before each reply | The voice waited for the whole text | She speaks as soon as the first sentence is ready |
| Memory work slowed the conversation down | Both used the model at the same time | Conversation comes first; memories wait for a quiet moment |
| No model was loaded, and she still looked ready | The state shown did not follow the engine | Mio goes on with what works, and says plainly what is missing |

Some decisions did not come from a fault, but gave Mio her shape:

- **Two listeners.** A light one for the commands, always on; a precise one for conversation. Each does one thing.
- **A command is said alone.** In a sentence, the same words are only words.
- **Plain code for the PC, a model for conversation.** What must be certain is never left to a model.
- **One application to install.** Every service comes with it, already connected to the others.
- **Nothing disappears unless it was asked for.** Pictures, settings, memories and lists belong to their user.

## Paths that were abandoned

| Tried | Why it was left |
| --- | --- |
| Several local conversation models | Too slow by voice, stage directions in every reply, invented commands, or the instructions copied aloud. See the changelog |
| Other speech engines and voice cloning for French | Accent, speed, or one more environment to install. One engine now speaks the three languages |
| Remembering through key words and a visible memory command | The right memory must come by itself, from the meaning |
| Consultations started by the models alone | They talked among themselves; the human leads |
| Checking "stop" and "sleep" with the full transcription | Too late to be useful |
| Waiting for the whole reply before speaking | Silence feels like a failure; she speaks after the first sentence |

## How we work now

- **Real use first.** A generated test prepares a change; it does not prove it. Logs and real sentences decide.
- **Believe what the user saw.** Look for the cause before explaining that it should work.
- **No cause without evidence,** and what was not tried is said to be not tried.
- **What people changed belongs to them.** An update never touches it.
- **Explain what something is for,** in everyday words, with an example.
- **Say what will change, then change only that.** An idea is proposed, not added.
- **Ask when a request can be understood in two ways** instead of choosing the easier one.
- **Correct the cause.** A new threshold or a new list is often the sign that the problem was not understood.
- **Remove what is no longer used,** in the same change.
- **Read everything before publishing:** code, instructions, translations and settings.

## What still depends on real life

Automatic tests cover the commands, the installer, the settings and the start and stop of a session. They do not say whether
a conversation is pleasant, whether a voice is recognized in a noisy evening, or whether she speaks at the right moment. Only
people living with her can say it, and this is where the next corrections will come from.
