# Changelog

All notable changes to Mio Chat App, with the reasons behind them, so the evolution of the project can be followed.
Dates are in YYYY-MM-DD format. Source snapshots are tagged `source-YYYY-MM-DD`.

## 0.3.2 — 2026-12-25 (`source-2026-12-25`)

- *Problem:* an empty purple bar could appear at the top of the chat while Mio was loading, then cover the title of her first
  message. *Cause:* a double click in the still empty chat selected its empty line, and the selection was put back at the same place
  after each change, whatever the text had become. *Fix:* nothing can be selected in an empty chat, and a selection is kept only while
  the selected words are still there.

## 0.3.1 — 2026-12-24 (`source-2026-12-24-2`)

- *Problem:* words of a voice command could still come back in the chat, as a sentence for Mio. *Cause:* the microphone stayed open
  while the command was done, and each place that keeps sound or words was cleaned separately; one was always missed. *Fix:* one
  simple order for every command. The microphone is closed, the command is done, everything is emptied, and only then the microphone
  opens again.
- *Problem:* a command said by halves was sent to Mio as a sentence. *Fix:* when Vosk and the speech-to-text both heard the words of a
  command, it is shown as not done, and never reaches her.
- "Stop" cancels only the commands waiting for dictated words, also when it is said right at the end of them.

## 0.3 — 2026-12-24 (`source-2026-12-24`)

Changes made since 0.2.

### Added
- **Voice commands for the PC**, in a panel inside the chat window. The words to say are chosen by the user, in English or
  in French, and follow the interface language; clicking works without voice and before Mio is started; favorites.
  Applications (open or close on screen N, in front, minimize, maximize, left or right half, from one screen to another),
  Windows volume, sound output, media keys, folders, a screenshot of a screen into the message, message box (dictate,
  clear, send), dictation into other chat applications. Chrome and Firefox: tabs, back, forward, page numbers, scroll,
  visible links by their words, bookmarks. YouTube and Google: search, open, play, full screen, sections. Pages are read
  through Windows accessibility: no extension, no key, nothing downloaded.
- The voice commands of the Claude application have their own section, after Google: message box, clear, send, stop, open and close on a
  screen, in front, move to a screen, minimize, maximize, left and right.
- Each section of the list says what it is for and what it needs on the PC; each command with words to choose shows a ready-made example.
- Commands also work while Mio sleeps; "start" and "shut down" work by voice before Mio is loaded.
- "Select player" chooses the program the video commands act on (volume, mute, play, pause, next, previous).
- **Thinking effort** of the online models, chosen for each model on the pages of Mio, GPT and Gemini.
- **Mio asks to speak** with a short call when she can help in a conversation that is not addressed to her. Her model then
  understands the answer: she speaks, waits (a timer started by the program gives her the floor back) or drops it.
- Voice sample recorder in Quick setup and in People, with the sentences to read; Quick setup on one page.
- Text shown every 2 s while someone speaks. The reason is shown when Mio cannot answer.
- Mio knows when the previous conversation ended. The chat window reopens where it was.
- Adult and child modes open the conversation once, with one follow-up.
- MIT [license](LICENSE) for the code of Mio Chat App.
- Complete [guide to voice commands](VOICE-COMMANDS.md), and [how Mio was developed](DEVELOPMENT.md): how faults were found, and the decisions that made it work. The [engineering log](ENGINEERING-LOG.md) details the model tests and the trainings.

### Changed
- **Speaker recognition: ReDimNet2** (MIT license, 51 MB) replaces ECAPA. A sentence is cut at its short pauses and each part
  is named. Record the voices again in General › People after an update.
- Online engines use a 40,000-token context; chat history up to 10,891 tokens and memories up to 5,445. A message can now
  hold 1,624 tokens instead of 1,024.
- The personality file of the second mode follows the name given to the mode.
- Mio's voice follows the Windows audio output.
- Switching between online engines applies at once.
- A sentence added by an update never replaces one already used in the user's own list.

### Problems, causes and fixes

**Who is Mio talking to?**
- *Problem:* she answered sentences said to somebody else. *Cause:* her instructions said in several places that every
  sentence heard was for her, while asking her to stay silent when it was not. *Fix:* the text now says that the microphone
  picked up a voice in the room, and who is speaking, without saying for whom.
- *Problem:* she replied to the main user when another person had spoken. *Cause:* a spoken sentence reached her model
  without a name. *Fix:* each spoken sentence carries the recognized names, one line per person.
- *Problem:* "go ahead", "not now" and "in ten minutes" were read by a list of key words and often missed. *Fix:* her model
  receives what was said in the room and understands the answer itself; the program only runs the timer.
- *Problem:* she spoke of old exchanges as if they were happening. *Fix:* her spontaneous lines are told that past exchanges
  are over, and never to invent a fact; the first one no longer comes 20 seconds after waking up.

**Voice commands**
- *Problem:* "sleep" was often ignored. *Cause:* it waited for the end of the sentence and its transcription, and no sentence
  was open in 6 of 21 cases. *Fix:* the word alone is obeyed at once when nothing else was heard in the 3 seconds before;
  while Mio talks it cuts her, like "stop". The 21 recorded cases were replayed: 8 of the 9 false ones are blocked by this
  rule, and the ninth, in the middle of a long sentence, by the next one.
- *Problem:* a wake word or a command inside a long sentence acted. *Fix:* it is ignored once somebody has been speaking for
  more than 4 seconds.
- *Problem:* "stop" had to be shouted while Mio was talking. *Cause:* not the volume but the voice check: her own sound mixes
  with the voice (scores 0.26 to 0.40 for 0.35 asked). *Fix:* 0.20 is enough while she talks.
- *Problem:* Mio shut down in the middle of a conversation. *Cause:* the command listener heard "shut down" in ordinary words,
  95 % sure and with the right voice, so no threshold could have stopped it. *Fix:* the speech-to-text checks the sentence
  and cancels the command when it hears other words; then the window asks OK or No, and no answer cancels.
- *Problem:* a badly heard volume could be very loud. *Fix:* above 85 it asks for confirmation; 30 seconds to answer, a lower
  confidence for the short answers, and an answer refused for its voice is obeyed when repeated within 8 seconds.
- *Problem:* invented commands from noise, music or the television. *Fix:* the voice of every command is checked; while Mio
  sleeps this is done before anything is transcribed.
- *Problem:* a second command was ignored until the first one was over. *Fix:* two commands in one breath are both done, and a
  second decoder answers 0.16 to 0.36 s after the last word instead of 0.6 to 1.5 s.
- *Problem:* the text of a command came back as a message to Mio. *Cause:* its sound was still sent to the speech-to-text.
  *Fix:* that sentence is closed and dropped, and its sound leaves the 3 seconds kept in advance: it was added to the
  beginning of the next sentence. Commands are shown in a small window above the chat, never in the chat or the memory.
- *Problem:* "open YouTube" and searches opened a new tab each time. *Cause:* while a video plays, Chrome names its tab with
  no-break spaces that were not expected. *Fix:* the tab is recognized, also when it is hidden behind another one.
- *Problem:* "message box" followed by a sentence only opened once everything had been said, and a word of the sentence could
  be taken for a command: the sentence then went to the chat. *Fix:* the key words open it at once, Mio waits ten seconds for
  the first word, and nothing but "stop" is a command until the sentence ends. The same for "search YouTube for", "Google
  search", "Chrome open"… A key word inside a sentence is never a command.
- *Problem:* the words of a command flashed in the chat before going away. *Fix:* live text waits until it cannot be a command.
- *Problem:* the warning about a sentence used twice was small, and some cases were saved without a word. *Fix:* nothing is saved,
  both commands are named and their fields turn red.
- *Problem:* bringing a program in front could open its menu, which then took the first letters of a dictated message. *Fix:* the
  menu is never opened, and nothing is typed or sent unless the cursor is in the message box.
- *Problem:* adding an application to the voice commands meant finding its program file, which Windows hides for Store
  applications. *Fix:* **Edit › + Application** lists every application of the Start menu, with a search. An application that is
  not on the PC is said to be not installed.
- *Problem:* a sentence said right after "stop" or another command lost its beginning, up to 1.2 seconds. *Cause:* the
  microphone was emptied when the command was accepted, a moment after the word had ended. *Fix:* detect, check, empty up to
  the end of the word, do it, listen again; what is said meanwhile is kept for the next sentence.

**Speech-to-text**
- *Problem:* "stop" disappeared from "stop joking". *Cause:* command words were erased from every message. *Fix:* only a
  message made of nothing but command words is ignored.
- *Problem:* a French sentence was refused as Spanish. *Cause:* the check of the text replaced the language heard. *Fix:* an
  allowed language that was heard is kept.
- *Problem:* a reply of Mio was cut in the middle: one of its sentences had been taken for Dutch. *Fix:* the language is
  judged on the whole reply, no longer on each sentence, except in child mode.
- *Problem:* the same word written up to 223 times. *Fix:* words repeated eight times or more in a row are removed, the rest of
  the sentence is kept.
- *Problem:* a sentence was lost when its end could not be transcribed. *Fix:* its beginning is kept.
- *Problem:* unclear speech was always taken for French, even with the English interface. *Fix:* the language of the interface
  is kept, and any allowed language heard clearly wins.

**Speaker recognition**
- *Problem:* known people were not recognized. *Cause:* mostly reference samples recorded with another microphone. *Fix:* the
  recorder uses the microphone Mio listens to, and refuses a silent, short or saturated sound.
- *Problem:* a tired voice or another language fell under the threshold. *Fix:* thresholds follow the length of the sentence,
  and the voice must be clearly ahead of the second one.

**Memory and context**
- *Problem:* long texts were refused below the announced limit. *Cause:* the instructions written around the message were
  counted twice. *Fix:* they are counted once, with the rules.
- *Problem:* a photo sent without text was missing from the history, and Mio spoke of the previous one. *Fix:* it is recorded.
- *Problem:* in child mode the whole list of outfits was given to the model. *Fix:* only the safe outfit chosen for this mode.
- *Problem:* after "stop", the words of the exchange stayed in the waiting list of the memories. *Fix:* they are erased from it
  as soon as they are processed or canceled.
- *Problem:* some warnings of the log files quoted a sentence. *Fix:* they give its length only, unless detailed logs are on.

**Voice, pictures and assistants**
- *Problem:* Mio stopped speaking after a first sentence ending with "...". *Cause:* the dots were cut off and sent alone to
  the voice, which returned an empty sound. *Fix:* "..." stays with its sentence, and a piece without a letter is not sent.
- *Problem:* called by GPT or Gemini, Mio could not say what was in the pictures sent to her a few minutes before.
  *Cause:* she only received her last six messages, without her notes on the pictures. *Fix:* she now reads her usual recent
  chat, within the same limit; GPT and Gemini receive the notes with their own last messages. She also knows that the
  other assistant is the one talking to her, and answers it instead of the user.
- *Problem:* erasing the text of a message also removed its pictures, without a word. *Fix:* the keyboard and the voice only
  erase the text; a picture leaves by right click → Delete picture, the Remove button, or its own voice command.

**Windows and settings**
- *Problem:* after a change of language, Settings showed "This module has no editable configuration file yet". *Cause:* two
  functions with the same name: the translations were loaded instead of the pages. *Fix:* each has its own name.
- *Problem:* Quick setup replaced the saved microphone and model by empty ones. *Fix:* it starts from the saved settings, and
  writes nothing when a part is missing.
- *Problem:* Save + Reload could do nothing without a word. *Fix:* it says why.
- *Problem:* a wrong Gemini key was reported as an unreachable server. *Fix:* the answer of Google is recognized.
- *Problem:* after an update, new token ceilings and corrected original settings were not applied. *Fix:* the installer
  replaces the values the user never changed, and keeps all the others. It no longer brings
  back the sample people beside the user's own.
- *Problem:* in French, the page of the memories stayed partly in English, and texts mixed "tu" and "vous". *Fix:* everything
  is translated, in one tone; technical messages are written in plain words, and the lists of choices are translated too.
- *Problem:* after a change of language, only the commands for the PC followed; the words to wake, stop and call Mio stayed in the
  former language. *Fix:* all the original words and texts follow, both ways. What the user wrote never changes.
- *Problem:* the installer did not check the Microsoft Visual C++ libraries, and the English voice fetched a pronunciation file at its
  first sentence. *Fix:* both are handled during the installation; Microsoft's installer opens only if needed, for the user to accept.
- *Problem:* on the PC, a context between 17,384 and 32,600 tokens was refused by the settings page. *Fix:* the values proposed always fit,
  so that a powerful graphics card can run a larger local model.
- Explanations of the settings and of the commands simplified, so that Mio is accessible to as many people as possible.

### Decided: the model that answers also decides whether a sentence is meant for Mio
Mio listens with an open microphone, so for every spoken sentence she must know whether it was said to her, to
someone else in the room, or to nobody. Local models were tried first, trained and untrained, before relying on the
online model.
- **A small trained "arbiter"** (mmBERT classifier, about 20 ms per sentence on the second graphics card). Trained on
  synthetic conversations written by an online model: 2,923 examples, then 335 more conversations (with people
  talking to themselves), then random French, English and Japanese first names drawn at each training pass, plus the
  names set in the People page. Generated tests: 97 to 99 % right. Real sentences replayed from the logs: 124, then
  170, then 179 out of 196 recognized as meant for Mio. Checked by hand one by one, the real sentences gave only
  **78 / 97**: it stayed silent when spoken to and answered sentences said to other people. Generated tests were far
  too flattering.
- **Small local language models without training**, on the same 97 checked sentences: Qwen 3.5 4B 72 / 97,
  Ministral 3B 60 / 97, Ministral 8B unstable from one wording of the instruction to another.
- **Decision:** the arbiter is switched off (kept, `settings/components/decision.json`, mode `off`). The language
  model that answers now decides itself for each spoken sentence: it simply answers, asks one short question when the
  sentence is not clear, asks to speak, or stays silent ("Not for Mio" is shown next to the sentence; nothing is said or
  kept in the history). Typed messages always get an
  answer. A large online model does this well; a light online model and the small local models made too many mistakes,
  so Mio relies on the online model for this. No rules or thresholds were added in front of the model: the only
  filters left are the speech-to-text confidence floor (30 %) and the allowed languages.

### Tested: local models for conversation and for controlling the PC
- **Conversation** (real requests replayed through LM Studio): Gemma 3 12B fine but slow to read the prompt (2.6 s);
  Qwen3-VL 8B fast (0.5 to 0.9 s) but copied parts of the prompt; Qwen2.5-VL 7B leaked the prompt; Ministral 3 14B wrote
  stage directions in every answer; Qwen3.6 35B-A3B took 24 s per turn; Gemma 4 12B invented commands; Qwen3.5 9B the
  best compromise (1.7 to 2.1 s, 68 tokens/s). Written examples in a prompt are copied by small models: the tone is now
  described instead.
- **Tool calls for PC control** (56 orders that need a tool / 24 new orders / 10 picture questions, memory on the
  card): Qwen3.5 0.8B 30 / 10 / 2 (1.2 GB), Qwen3.5 2B 42 / 16 / 6 (2.4 GB), Ministral 3 3B 52 / 18 / – (3.0 GB),
  Qwen3.5 4B 50 / 19 / 10 (3.9 GB), Gemma 4 E2B 52 / 21 / 7 (2.8 GB), Gemma 4 E4B 55 / 24 / 7 (4.3 GB), Qwen3.5 9B
  55 / 23 / 10 (6.4 GB). Almost all of them agreed to send a whole user folder to the recycle bin. **Decision:** simple
  PC actions are plain code (the voice commands above), with no model.
- **Speaker recognition** (80 voices, part of known voices found for a whole sentence / 3 s / 2 s / 1 s / 0.5 s):
  W2V-BERT 2.0 (2.35 GB) 97 / 99 / 97 / 76 / 18 %; ReDimNet2 (50 MB) 95 / 99 / 96 / 67 / 7 %; ERes2NetV2 large
  85 / 93 / 83 / 47 / 5 %. ReDimNet2 chosen: almost as good, 47 times lighter, MIT license. Failures on real recordings
  came from reference samples recorded on another microphone, hence the recorder above.

## 0.2 — 2026-12-14 (`source-2026-12-14`)

Code taken over by Claude; quick setup, memory, pictures and new voices.

### Added
- Quick setup: name, voice, language model and microphone in one window, with a connection test.
- One installer for English and French; updates keep settings, voices and memories.
- Language model choice: LM Studio, ChatGPT plan, Gemini, OpenAI, Claude, OpenRouter, OpenCode or another server.
- Pictures: a short description stays in the chat history for the next messages.
- Long-term memory by day, week, month and year, with a page to read and correct it.
- French, English and Japanese voices in one engine; RVC voice changer included with three voices.
- Connection to Mio Avatar: lip sync, outfits and poses.

### Changed
- A service that fails no longer stops Mio.
- Settings, README and user guide rewritten; sources moved to `src/`.
- README: demonstration video added.

## 2026-11-13 (`source-2026-11-13`)

### Changed
- Improved settings, multi-screen navigation, voice and text commands, and controls for optional modules.
- Installation updates; French and English documentation refreshed.

## 2026-10-30 (`source-2026-10-30`)

### Added
- Anonymous Mio source published with Windows installer guides.
- Google Drive downloads for the Windows installers.
- Feature list and companion screenshots in the README.

## 2026-10-27

- Initial release of Mio.
