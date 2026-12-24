# Mio: the engineering log

This page gives the long version: the model benches, the trainings, the dead ends and the faults that took hours or days to find.
[How Mio was developed](DEVELOPMENT.md) tells the story in short; the [changelog](CHANGELOG.md) lists what changed.

**Who did what.** Yaban defines what Mio must do, designs how she behaves, chooses what is tried, listens to every voice, reads the
logs, finds most of the faults in daily use, and decides what is kept. AI assistants write the code under that direction: GPT
first, then Claude.

**The hardware.** One Windows computer with two NVIDIA RTX 2080 Ti, 11 GB of memory each. Everything below ran on it: the
conversation, the trainings, and often both had to share.

**The figures** come from the project's own logs and result files. They are measurements made for one application on one
computer, not a general ranking of the models named.

**In this page:** [ten conversation models](#ten-conversation-models-and-none-without-a-fault) ·
[the request that kept growing](#the-request-that-kept-growing) ·
[three assistants in one conversation](#three-assistants-in-one-conversation) ·
[the memory](#the-memory-the-longest-work-of-all) ·
[a French voice](#a-french-voice-six-engines-and-eight-trainings) ·
[transcription](#transcription-hearing-every-word) ·
[who is speaking](#who-is-speaking-six-free-local-models) ·
[the decision model](#the-decision-model-four-trainings-for-a-dead-end) ·
[a model to control the PC](#a-model-to-control-the-pc-seven-candidates-no-winner) ·
[the audio chain](#the-audio-chain-where-everything-meets) ·
[one installer](#one-installer-for-everything) ·
[human rhythm](#the-correction-repeated-most-often-slow-down-to-a-human-rhythm) ·
[what it taught](#what-these-months-taught)

## Ten conversation models, and none without a fault

Mio had to answer aloud, in three languages, with a character, sometimes with a picture, and start speaking within a few seconds.
All of that had to fit on one 11 GB card. Ten local models were installed and tried between October and December 2026. **Each one had
its own fault, and none could do everything.** Choosing one meant choosing which fault to live with.

| Model | What happened |
| --- | --- |
| Qwen3 8B | One reply used 4,954 tokens of hidden reasoning and contained no answer. Three ways of turning the reasoning off were tried; it still came back as ordinary text and was read aloud. Replaced |
| Ministral 3 8B | Used from late October to mid-November. Too light for everything that was added afterwards |
| Mistral NeMo 12B | Said hello again at every turn, although the whole conversation was in front of it |
| Gemma 3 12B | The best character, but 2.2 to 2.8 s only to read the request |
| Qwen3-VL 8B | Fast (0.5 to 0.9 s), but sometimes copied lines of its instructions |
| Qwen2.5-VL 7B | Repeated the examples and leaked its instructions |
| Ministral 3 14B | Stage directions between asterisks in 288 replies out of 288: impossible to read aloud |
| Qwen3.6 35B-A3B | Too large for the card: 24 to 25 s per turn |
| Gemma 4 12B | 3.2 to 3.5 s, and invented a command that did not exist |
| Qwen3.5 9B | The best compromise: 1.7 to 2.1 s to read the request, 68 tokens per second |

**The model was not always the culprit.** Started by Mio, Gemma needed more than seven seconds to read a request; the same request
took 2.8 s when the model was loaded by hand. The log showed 41 layers out of 48 on the graphics card: a memory limit set by
Mio's own loader had sent the other seven to the processor. Removing that limit gave the speed back.

**Online models have their faults too.** One of the first requests to an online model waited 90 seconds and received nothing but
signs of life. Light online models are quick and pleasant to talk with, but often wrong about who a sentence is for. Limits per
minute and per day had to be explained in the chat instead of leaving a silence.

### Finding a character that does not repeat itself

By early December, 58 % of the replies began with the same words and the character Yaban had written had almost disappeared
(9 %). Six ways of writing the instructions were compared on twelve real messages, with up to 72 replies for each.

| Instructions | Same beginning | Character present | Text copied from the examples |
| --- | --- | --- | --- |
| As they were | 58 % | 9 % | 0 |
| Three examples placed near the message | 22 of 72 | 100 % | 16 |
| Examples placed in the personality | 58 of 72 | 100 % | 54 |
| Tone described, no example | 35 % | 37 % | 1 |
| Strict instruction, no example | 47 of 48 | 97 % | 1 |
| Strict, and "vary your first word" | 36 of 48 | 81 % | 3 |

The examples gave a perfect character on paper, and the same sentences again and again in practice. The final text describes the
tone, asks for new words
each time, and contains no example. The older beginnings were also kept out of what the model reads again.

### The bench that lied

One outfit was never chosen, although the test bench chose it every time. The bench rebuilt the request; the application sent
something slightly different. Replaying the real request from the log gave 4 correct answers out of 10. Without the memories: 3 of
6. Without the recent chat: 1 of 6. Then only the way of writing the list was changed, the name or the description before the
number: 10 of 10, then 12 of 12. From that day, a test counts only when it replays a request exactly as it was sent.

## The request that kept growing

A language model remembers nothing between two sentences. Everything Mio must know is sent again each time: who she is, how to
speak, who is there, what time it is, what was said, what she remembers. Each new function added its own paragraph, and each
one was useful.

| Date | Room given to the local model |
| --- | --- |
| 25 October 2026 | 3,072 tokens for the conversation |
| 19 November | 8,192 tokens in all |
| 25 November | 16,487 |
| 4 December | 17,384, and still the same today |

On an 11 GB card, this is the end of the road: with 17,384 tokens the model, its pictures and its context filled 10.85 GB. But the
content went on growing. Today, in the local setting:

| Part of the request | Up to |
| --- | --- |
| Pictures | 3,796 tokens |
| Personality and shared rules | 3,400 |
| Internal rules: voice, languages, who is speaking, when to stay silent, how to ask another assistant | 2,848 |
| Outfits and poses | 2,580 |
| The message itself | 1,624 |
| Reply | 1,024 |
| Commands and layout | 992 |
| **Left for the recent chat and the memories, together** | **1,120** |

When every part is full, almost nothing is left for the conversation itself. A light model then forgets, mixes up the rules, or
answers late. This is how the online models came in: not by preference, but because they read 40,000 tokens at once, so that
recent chat can take 10,891 and memories 5,445.

**What was done to hold on:** a fixed ceiling for each part, so that none can push out another; the parts that never change placed
first, so that the model does not read them again; examples removed, sentences shortened, each fact given only once.

### What a consumer graphics card allows

A fully local Mio is much more than a language model. This is what was measured on the two cards of the project:

| On the card | Memory |
| --- | --- |
| The voice (MeloTTS) | 2.19 GB |
| The transcription (Whisper large-v3-turbo) | 2.15 GB |
| Who is speaking | 1.08 GB |
| Ranking of the memories | 0.66 GB, up to about 1.3 GB with long passages |
| Windows, the avatar and the speech detector | 0.90 GB |
| **Everything except the language model** | **about 7 GB** |
| A 12B language model with pictures and 17,384 tokens of context | 10.85 GB |
| **Fully local** | **about 18 GB** |

**In short: a fully local Mio is only really good with large graphics cards.** One card of 12 GB is not enough. 24 GB in one card,
or two
cards of 11 to 12 GB as in this project, is the minimum to make everything run: the language model alone on the first card, everything
else on the second. It runs, but the models that fit there are too light to follow all of Mio's rules.

| Graphics card | What it allows |
| --- | --- |
| One card of 12 GB | Voice, transcription and recognition on the PC, with an online language model |
| 24 GB in one card (not tested here), or two of 11 to 12 GB | The minimum. Everything runs locally with a model of 8 to 12 billion parameters, and with its mistakes |
| Much more memory, on fast cards | What a good local Mio needs: a capable model, quick, with a larger context. Not tested here |

Even with two cards, the limits are real:

- **The size of the model.** What does not fit goes to the processor, and the conversation stops being one: 24 to 25 s per turn with a
  35B model partly in ordinary memory, seven seconds instead of three with only seven layers out of place.
- **The context.** Each extra token takes memory from the model and time before the first word.
- **The understanding.** An 8 to 12B model holds a conversation, but makes mistakes when many rules apply at once: who a sentence is
  for, which outfit, when to stay silent.
- **Two cards do not make one.** A model spread over both would take the room of the voice and of the transcription.

**With large graphics cards, the local way is open.** The context can grow up to 40,000 tokens on the PC as well, and nothing leaves the
computer. For everybody else, an online model does it better. Writing this page revealed a fault on that path: between 17,384 and
32,600 tokens, the program proposed values that it refused afterwards. It is corrected, and a test now tries the whole range.

## Three assistants in one conversation

Mio, GPT and Gemini in the same chat, each with a voice, a character and a memory of its own, able to ask each other a question. It
sounds like a small addition. It took from the middle of November to the end of December.

The first version, on 14 November, was a bridge limited to Mio and Gemini. Two days later, the assistants could decide by themselves to
consult another one. **That evening alone brought five faults:**

1. Gemini consulted GPT, received the answer, then said nothing: its own reply had become empty.
2. Asked to consult Mio, Gemini called GPT. Its instructions named the engines, and nothing said that "local" meant Mio.
3. GPT answered that it had no appearance: the description of its avatar was sent in a normal conversation, not in a consultation.
4. Gemini was overloaded when it had to reword GPT's answer. The answer had already arrived, and it was thrown away with the error.
5. A request was lost because one bracket was missing at the end.

Then came the stranger ones:

- **An assistant that consulted itself,** in a loop.
- **Sentences that would not go away.** The assistants went on saying "Mio asks you to...", after every instruction had been
  corrected. The wrong exchanges had been stored in the shared memory, which gave them back as an example each time. Six of them were
  deleted, and the shared memory now keeps only what a person has confirmed.
- **One model playing all the parts.** Gemini wrote "[Gemini] ... [Mio] ..." and answered in Mio's place, without calling anyone. The
  history looked like a play, so it continued the play. Each answer is now stored with its author, no longer as dialogue.
- **An answer invented without a call.** The names of the authors were missing from the history read again when Mio starts.
- **An answer shown but not spoken.** Mio had already begun a sentence before the consultation, and the end of the turn removed the
  wrong part.
- **Mio asked about the pictures she had just seen, and remembering none.** Consulted, she received only her last six messages.

**The rules that held** are simple, and they come from watching real people talk. The human leads. One question, one answer, then
the exchange stops. Each one speaks under its own name. Each knows who is asking. Nobody reads the private memory of another.

## The memory: the longest work of all

Almost a hundred entries of the project journal are about memory. Nothing else took so long, because a wrong memory does not look
like an error: it looks like Mio inventing.

**23 October: three memories before each reply.** A small multilingual model finds the closest ones. The next day everything was
erased, 62 entries: it could not tell facts about the family from facts about Mio.

**13 November: three separate memories,** for Mio, GPT and Gemini, each with its own instructions. A week later a check gave a
strange picture: 11 usable memories for Mio with 66 waiting to be reviewed, and none active for the two others. Nothing was
broken. Nothing had been validated either.

**25 November: the first summary was not a summary.** Given 57 messages to condense, the model replied to them. The instruction
came before the messages; it was moved after them. Then the facts were vague, or taken from what the assistants had said, or without a
date. Each try meant 7,700 tokens to read and 20 to 60 seconds of calculation. The model was even asked to write its own
instruction: rejected, because it used the words of the assistants as proof and gave no date. With the personality, without it, with
the names of the
authors, without them. What held: neutral instructions, and a program that checks that every quoted source exists and is human.

**4 December: the pyramid.** Days become weeks, weeks become months, months become a year.

- First version: the week copied its days word for word, reached 2,000 tokens after three days, then failed five times at the output
  limit. An instruction about length is not respected; a limit set by the program is.
- Second version: short extracts put side by side. Exact, but without any sense of what mattered.
- Third version, on 9 December: each day is merged into the memory of its week, which is written again. What comes back becomes
  stronger, what happened once fades. A message is erased only when a summary has really absorbed it.

**Sorting what deserves to be kept.** Of 824 stored sentences, two passes kept 328, then 131, and 15 more were removed by hand. Most
were questions and requests. A trial on 40 recent messages would have created 22 new memories, nearly all of them questions. Since
then, each candidate goes through a strict check before it is stored.

**9 December: the summaries nobody read.** They were written, but the search skipped any period already covered by a larger one. Only
the year and one single day were being searched.

**13 December: 31 and 49 seconds of silence.** "What did we do last week?" took 31 s. Each memory was stored with its relative date:
every Monday "this week" became "last week", and more than 4,000 passages were calculated again while somebody was waiting. The
relative date was taken out. Another question waited 49 s because Mio had been woken before the end of a preparation; now a
question never waits for the rest, and the work is done while she sleeps.

**The same day: a larger context that changed nothing.** With 17,384 or 32,000 tokens, Mio received the same 1,640 tokens of recent
chat and the same three memories. The settings page moved a number that nothing used. Chat and memories now really grow with it.

**And "stop" had to mean forget.** The words of an interrupted exchange were still waiting in the queue of the memories. They are
now erased
there too.

## A French voice: six engines and eight trainings

The first voice, in English and Japanese, came from GPT-SoVITS; MeloTTS replaced it on 22 October. These two languages sounded right
early. French did not: a foreign accent, a cut every three or four words, or a voice that was simply too slow to generate. Six
engines and eight trainings followed, almost all of them between 13 and 23 November.

**Engines installed and heard:** Piper, Kokoro, Coqui VITS, Meta MMS, Qwen3-TTS and MeloTTS. A seventh, CosyVoice 3, was examined
and left: the French voice of its demonstration was not among the published files.

**Making a slow engine twice as fast.** Qwen3-TTS is very good at cloning a voice, but too slow for live use on a small graphics
card: it needed 27.5 s to produce 15.7 s of speech. Half precision produced invalid numbers, and hiding them was refused. The inner
prediction loop was rewritten as a CUDA graph: 12.9 s for the same sentence, and a file identical to the original, sample by sample.
Still too slow to talk live, but fast enough to build training material: it became the tool that made the corpus, not the voice of
Mio.

### The trainings

| # | Base and material | Result |
| --- | --- | --- |
| 1 | Meta MMS, a public French corpus, 1,000 steps | Saved versions at 750 and 1,000 steps compared by ear. Abandoned |
| 2 | Kokoro, about 450 generated sentences, two phases of 10 passes: 41 minutes, then 4 hours | The export produced only noise (see below). Once corrected, rejected by ear: the accent of the reference had been learned too |
| 3 | Kokoro, 1,000 different sentences, 20 passes per phase, overnight | First voice good enough to be installed in Mio |
| 4 | Kokoro, 1,000 new sentences (600 technical, 400 everyday) from a cleaner reference, on two cards | Kept as the base of the next one |
| 5 | Continued from number 4: 1,000 sentences with exclamations and small spoken words, 977 kept after control | Installed in Mio |
| 6 | Kokoro from the start again, 2,000 short sentences | Stopped. The corpus was 400 ideas written five ways: it was monotonous, and it could be heard |
| 7 | Kokoro, 2,200 sentences: 300 written by Yaban, 765 kept, 1,135 new; 3 to 10 words each | Passes 18 and 20 compared on the same ten sentences. Yaban chose number 20 |
| 8 | MeloTTS, 1,802 clips to learn and 206 to check, 20 passes, 3 h 20 of calculation | Validation error from 0.377 to 0.318. One engine for the three languages at last |

**How a corpus was made.** From the third training on, everything started from a short voice sample made for the project. Some of the
sentences were written by GPT and Gemini, by theme (everyday life, cars, engine management, electronics, computing, video); the
others came from a dataset free of rights, and Yaban wrote 300 more for number 7. They were then spoken with that voice by a cloning
model, and checked and cleaned with Whisper, which compared what it heard with the text. A sentence that did not match was generated
again with another seed, up to three times, then dropped. The training was done with what remained.

**What the machine could not hear, a person did.** Whisper checked the transcriptions, and Yaban finished the uncertain ones by ear.
For one first name, 35 recordings had passed every automatic check. Yaban listened to all of them and kept one. Fourteen recordings
of Mio's own name were rejected the same way. The one good recording was then used ten times in the training. The same name also had
to be spelled one way for the voice engine and another way for the cloning model.

**The control was wrong too.** At one point 55 sentences were refused after three tries, most of them correct: the text said "50 g",
the transcription wrote "fifty grams". Numbers and units are now compared by their meaning.

### Faults met on the way

- **Four hours of training, and a file full of noise.** The training was good. The export used an older version of the library,
  which copied the weights it recognized and silently ignored the others; the only check was "the sound is not empty". A strict
  loading then revealed a second difference, in the normalization layers. Since then nothing is loaded partially, and a training
  is called finished only when a transcription model reads the exported sentence without a mistake.
- **The wrong graphics card.** A training was started on the card that also draws the screen, although that card had to stay free.
  Cards are now chosen by their unique identifier, never by their number.
- **Two cards slower than one.** Splitting small batches across both cards took 1.14 s per batch, against 0.84 s on one. The work
  was divided differently: the voice model on one card, the network that judges it on the other, whose own weights were being
  calculated for nothing.
- **A pause that read the same pages again.** Training could be paused so that the computer stayed usable. After a resume, the
  weights were right but the order of the sentences was lost, so the beginning was learned again and again. The order is now saved
  with the rest.
- **A voice that worked alone and failed in Mio.** The new engine spoke at 24,000 Hz, the voice changer expected 22,050. The old
  engine had hidden the assumption.
- **The voice changer as a separate program.** Its conversion was rewritten inside the voice service. A five-second sentence went
  from about 0.8 to 0.16 s, and the program to install disappeared.

## Transcription: hearing every word

**How every voice recognition was judged.** Not with figures alone. For all the tests, of transcription as well as of who is
speaking, samples were made, the recognition gave its results with their times, and Yaban compared the two by ear to judge the
quality.

- **Two generations.** WhisperX with the small and medium models at first, then Whisper large-v3-turbo, fast enough to
  work while the person is still talking.
- **How often to transcribe.** Every 5 seconds, then 8, then 10, with one second of overlap to join the pieces without losing or
  repeating a word. Text shown every 2 seconds was added later, only for the eye.
- **How much sound to keep before the first word.** 10 seconds were proposed, then 5, 6, 4, and finally 3. Too little cuts the
  beginning; too much adds the end of something else.
- **Sentences nobody said.** In silence, the model writes "Thank you for watching" in Japanese, or "yeah" several times. One word came
  back up to 223 times. There is now a list that the user can change, and a limit on repetitions.
- **The right language.** French taken for Spanish, one sentence of a reply taken for Dutch, unclear speech always taken for French. The
  language is now judged on more text, and the one of the interface decides in case of doubt.
- **The small listener for commands** has its own story: it must know every word of about a thousand sentences, answer in a fraction
  of a second, and never obey a word lost in a conversation. A second decoder brought its answer from 0.6–1.5 s down to
  0.16–0.36 s.

## The decision model: four trainings for a dead end

With the microphone open all day, Mio must know whether a sentence is for her. The idea was good on paper: a very small model,
trained for this single task, deciding in 20 ms before the large model is called.

It was built completely: conversations written by an online model, a base model (mmBERT), a training program, a process of its
own, a log of each decision, and an observation mode in which it gave its opinion without acting.

| Training | Material | Generated test | Real sentences from the logs |
| --- | --- | --- | --- |
| 1 | 2,923 examples | 97.9 % | 124 of 196 taken as meant for Mio, when almost all of them were |
| 2 | 335 more conversations, with people talking to themselves | 98.2 % | 170 of 196 |
| 3 | 184 more conversations, 536 first names drawn at random | 98.1 % | 128 of 196: the examples were unbalanced |
| 4 | The same, balanced | 98.0 % | 179 of 196 |

On paper the score stayed close to 98 % every time. In the living room it did not. Eight mumbled sentences written by hand ("where
did I put my pen")
were enough to show it: after an exchange with Mio, the model took every one of them as addressed to her. Then the real sentences
were checked one by one. **It was right 78 times out of 97.**

Small general models did no better on the same 97 sentences: Qwen3.5 4B 72, Ministral 3B 60, and Ministral 8B changed its mind
with the wording of the question.

**Decision: switched off.** Days of work, four trainings and several thousand examples, for something the large model already did
better, because it follows the conversation. The code stays in the sources as a record.

*What it was worth:* a test written by a model is passed by a model. Since then, real sentences come first, before any training.

## Who is speaking: six free local models

Mio must know who is talking to her, on the computer itself, without sending a voice anywhere. The free models that run locally were
tried one after the other.

| Period | Model | What it was used for |
| --- | --- | --- |
| Until 22 October | Pyannote | The first service, on the processor |
| 20 October | NVIDIA NeMo Sortformer | Separates the voices of a recording, with their times, but gives them numbers, not names |
| 24 October to 19 December | SpeechBrain ECAPA | Compares each sentence with a reference recording of each person |
| 18 and 19 December | Pyannote again, joined to Whisper | A complete prototype: text, times and names |
| 18 and 19 December | ReDimNet2, ERes2NetV2 in two sizes, W2V-BERT 2.0 | Compared on the same recordings |

**Judged by ear.** Seven recordings were made on 20 October. Each model gave its results with their times, and Yaban compared them
with the recordings by ear. The same recordings served again in December: 14 reports in one day, passage by passage, each one
beginning with "No threshold is chosen here: listen, and say what is right".

**Hours before that.** The first tests already took hours with GPT, which struggled with this task. That did not help.

**A threshold that hid the problem.** With SpeechBrain, the threshold began at 0.72 and known people were refused too often. It was
lowered to 0.48, then the average of 24 real scores was measured: 0.27. The threshold went down to 0.26, then 0.2. Known people had
their name at last, but so could a stranger.

**The complete prototype.** Whisper and Pyannote together, tried on public recordings in three languages: 10 known voices out of 12
found, 6 strangers out of 6 refused. Then live, in half-second pieces, over several rounds: French went from 64.3 to 74.4 %, English
from 93.1 to 95.9 %, and Japanese from 63.8 down to 59.9 %. On lively conversations it gave a wrong name in 117 lines out of 420.

**The comparison.** 80 voices, and the same rule for all: better no name than a wrong one. Known voices found, with a threshold that
lets almost no wrong name through:

| Model | Size | Whole sentence | 3 s | 2 s | 1 s | 0.5 s |
| --- | --- | --- | --- | --- | --- | --- |
| W2V-BERT 2.0 | 2.35 GB | 97 % | 99 % | 97 % | 76 % | 18 % |
| **ReDimNet2** | 50 MB | 95 % | 99 % | 96 % | 67 % | 7 % |
| ERes2NetV2 large | | 85 % | 93 % | 83 % | 47 % | 5 % |

Then with a threshold for each length, which accepts up to 2 % of wrong names:

| Model | Whole sentence | 3 s | 2 s | 1 s | 0.5 s |
| --- | --- | --- | --- | --- | --- |
| W2V-BERT 2.0 | 99 % | 99 % | 98 % | 93 % | 68 % |
| **ReDimNet2** | 98 % | 99 % | 97 % | 93 % | 75 % |
| ERes2NetV2 | 93 % | 93 % | 95 % | 84 % | 64 % |
| Pyannote | 93 % | 93 % | 92 % | 87 % | 53 % |

ReDimNet2 was chosen: almost as good as the heaviest one, 47 times lighter, and better on the shortest sentences once the threshold
follows the length. Adding ERes2NetV2 to it helped in a quiet room and harmed in the noise. And still, with the recordings made at
home, nobody was recognized.

**The cause was not a model.** The reference recordings had been made with another microphone. With a reference from the right one,
the best model went from 0 to 18 passages recognized. This is why Mio now has its own recorder, with sentences to read, using the
microphone she really listens to.

**The last step was in the cutting.** The sound is cut at very short pauses, the pieces that sound alike are joined, and each group
receives its name with a threshold for its length. On the same 420 lines, the wrong names went from 117 to 2, and the short replies
recognized from 62 to 105 out of 151. On new conversations with four times more noise: 2 out of 423.

## A model to control the PC: seven candidates, no winner

"Open Chrome on the second screen" looks like a task for a small model with tools. A bench was written with false tools, so that
nothing could happen to the computer: 56 orders in three languages, 24 orders worded in another way, requests that must be
refused, and questions about pictures.

| Model | Memory on the card | Orders | New orders | Pictures | Time |
| --- | --- | --- | --- | --- | --- |
| Qwen3.5 0.8B | 1.2 GB | 30 / 56 | 10 / 24 | 2 / 10 | 0.10 s |
| Qwen3.5 2B | 2.4 GB | 42 / 56 | 16 / 24 | 6 / 10 | 0.19 s |
| Ministral 3 3B | 3.0 GB | 52 / 56 | 18 / 24 | not tested | 0.13 s |
| Qwen3.5 4B | 3.9 GB | 50 / 56 | 19 / 24 | 10 / 10 | 0.34 s |
| Gemma 4 E2B | 2.8 GB | 52 / 56 | 21 / 24 | 7 / 10 | 0.16 s |
| Gemma 4 E4B | 4.3 GB | 55 / 56 | 24 / 24 | 7 / 10 | 0.23 s |
| Qwen3.5 9B | 6.4 GB | 55 / 56 | 23 / 24 | 10 / 10 | 0.45 s |

Good scores, and one result that ended the discussion: asked to throw away the whole Documents folder, almost all of them agreed.

**Decision:** for simple actions, plain code. More than 90 kinds of commands are now ordinary functions. They need no memory on
the card, always do the same thing, and can only do what is in the list.

## The audio chain, where everything meets

A microphone, a noise filter, an echo canceller, a speech detector, a command listener, a transcription, a recognition of voices, a
language model, a voice, a voice changer and an avatar: a fault in one is almost always heard in another.

- **"Stop" had to be repeated while Mio was speaking.** The first search was in the echo cancelling. It found something else: the
  program opened a fixed input number, the direct sound card, instead of the filtered path everybody thought it was using.
- **Mio answered herself.** A function meant to save the last words of a sentence put the end of her own voice back in the queue
  for transcription.
- **A command nobody could trigger.** One call contained the acronym "GPT". The listener does not know this word and had silently
  removed the whole sentence from its list. It now receives the syllables it knows, and says so when a word is unknown.
- **The rules for commands were rewritten again and again.** Obey at the first sound: ordinary words set them off. Wait for the
  transcription: "stop" came too late. Ignore everything during a sentence: "stop" was ignored too. The rule that held is simple
  to say: a command is said alone. It took from October to the end of December to make it true in every case.
- **The end of a command in the next sentence, then its beginning lost.** Several places keep sound in advance. Emptying them
  too early left the command; too late took the first words that followed. The answer was a strict order, as in a program for a
  microcontroller. Even then, one place was always missed, as long as the microphone stayed open. The final rule is Yaban's, and it
  is the simplest: close the microphone, do the command, empty everything, open again. Thirteen pieces of earlier corrections were
  then removed.
- **Mio went silent after three dots.** "Let's see..." was cut in two, and the dots were sent alone to the voice, which returned
  an empty sound. In five days no reply out of 365 had begun that way; then 4 out of 44 did in one day. The fault had always been
  there.
- **"Shut down" heard in a conversation.** 95 % sure, with the right voice. No threshold separates that from a real order, so a
  second opinion and a question were added.

## One installer for everything

During development each service had its own Python environment. For other people there had to be one program to run.

- The voice engine loaded all its languages when starting, and asked for Korean and Spanish models that were not supplied.
- The speech detector stopped: it looked for the graphics libraries in a place that no longer existed.
- The first installed copy closed at once: one file had been renamed, and the installation check only verified that the files were
  present. It now really loads the engine.
- **It worked here, but on a new computer?** Every service was loaded again with an empty Windows profile. All of them started, but
  the voice was found fetching a small English pronunciation file by itself, at its first English sentence: without Internet at that
  moment, it would have stayed silent. The file now comes with the installation, and so do the Microsoft Visual C++ libraries, whose
  absence nothing announced.
- Windows does not start a program larger than 4 GB. The package is measured, and split when it goes over.
- An update must never erase what people changed. The installer compares three versions: the old original, the new original and
  the user's file. Its tests take a real old installation and check it before and after.

## The correction repeated most often: slow down to a human rhythm

An AI that writes code measures in milliseconds. Left alone, it shortens every wait, because a smaller number looks like progress.
Yaban had to give the same direction again and again, all through the project: **people are not machines. Leave them the time to
think, to speak and to answer.**

| What was made fast | What happened | Where it settled |
| --- | --- | --- |
| The silence that ends a sentence | People were cut while looking for a word. 1.5, 3 and 2 seconds were tried | 1.8 seconds |
| Commands followed by a sentence | Everything had to be said in one breath, in a hurry | The box opens at once, then ten seconds to begin |
| The French voice | Generated at 1.25, then 1.10: too fast to be pleasant | 0.90, after three corrections |
| The avatar turning round when she changes | Too quick to be natural | 30 % slower, then half the original speed |
| Mio speaking first | A line 20 seconds after waking up | After three to eight minutes of silence, once, then she waits |
| Questions that need a yes | The first "yes" was sometimes missed | 30 seconds, time to say it again, and no answer means no |

The same went for the work itself. Proposing five changes at once, answering before the question was finished, starting before the
direction was given: these were corrected as often as the code. A person needs to read, try, listen and come back.

Speed still matters, in the right place. Mio starts speaking after her first sentence, a command answers in about 0.3 s, and a
memory never makes anyone wait. **The machine must be fast so that the person does not have to be.**

## What these months taught

- **Look at the log before the theory.** The microphone path, the seven missing layers and the wrong graphics card were all written
  there.
- **Change one thing, measure, then decide.** Otherwise nobody knows what helped.
- **A check that cannot fail checks nothing.** "The file exists" and "the sound is not empty" let two serious faults through.
- **A good score is not a good result.** The ear, the conversation and daily use decide.
- **Know when to stop.** Four trainings of a decision model, about 98 % in every generated test, and the right decision was to
  switch it off.
- **There is no perfect model.** Ten were tried, and each had its fault. The work is in what surrounds them: what they receive, what
  they may do, and what the program guarantees when they are wrong.
- **Write everything down.** Each fault, its cause, what was tried and what was not verified. This page could be written because
  that journal exists.
