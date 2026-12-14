# Mio Chat App: user guide

Every page of **Customize** explains its fields. This guide gives the order to do things and what is worth knowing.

## First start

1. *Quick setup* opens by itself. Enter your name and choose a recording of your voice: you speaking alone, 10 to 30 seconds, in WAV, FLAC, OGG or AIFF. It is required to talk to Mio by voice, because she answers only the voices she knows; without it, only the keyboard chat works. Keep the file where it is.
2. Choose the language model:
   - **LM Studio on this computer**: install LM Studio and download a model first.
   - **ChatGPT plan**: sign in with your ChatGPT account, no key.
   - **Gemini, OpenAI, Claude, OpenRouter, OpenCode**: paste the API key of that provider.
   - **Other server**: its address, and its key if it needs one.
3. Choose your microphone.
4. Press **Start**. The first start is the longest.

More recordings, and the other people Mio knows, are in **General › People**.

The 🌐 button switches the interface between English and French at once.

## Talking to Mio

| Say (English) | Say (French) | Effect |
| --- | --- | --- |
| Wake up Mio · Hey Mio | Réveille toi Mio · Hey Mio | Wakes her |
| Stop · Be quiet | Stop · Tais toi | Stops her answer, she stays awake |
| Sleep | Va dormir · Dors Mio | Puts her to sleep |
| Wake up GPT · Wake up Gemini | Réveille toi GPT · Réveille toi Gemini | Calls another assistant |
| Exit child mode | Fin du mode enfant | Ends child mode |

Every command can be changed in **Voice capture**. A new installation starts with the English commands. Commands are recognized with the model of the interface language: after switching to French, use **Restore default settings** on the pages of the commands and of the personality to get the French texts.

In the chat, Enter sends and Shift+Enter starts a new line. Pictures can be pasted or dropped. The picture itself is sent once; Mio keeps a short description of it, so you can talk about it in the following messages.

## The pages

- **General**: modules on or off, GPT and Gemini, people, family modes, spelling and pronunciation of names.
- **LLM**: the model of each assistant, its personality, whether Mio speaks first, discussions between assistants.
- **Voice capture**: microphone, background noise, commands, sentences to ignore.
- **Mio's voice**: speech engine and speed for each language, voice changer.
- **Face recognition**: camera and face service, both optional.
- **Mio's memory**: what is remembered and for whom. *Browse and correct memories* lists everything.
- **Advanced**: graphics cards, external voice server.

**Save** keeps a page. **Save + Reload** also applies it to the running Mio. **Restore default settings** puts the original texts and values of a page back, in the language of the interface; your people and memories are not touched.

## Adding a French voice

1. Open **Customize › Mio's voice** and click **Install a voice…**.
2. Choose the `.miovoice` file. Mio checks it and copies it; you can then delete the file.
3. Click **Save + Reload**.

The list on the same page goes back to the included voice, Siwis, or to another installed voice.

## Changing the voices

**Customize › Mio's voice › Voice changer** lists the installed voices, each with its slot number and its pitch. Give each assistant the number of the voice you want. **Import a voice…** adds an RVC voice from its `.pth` file or its ZIP; only use voices whose author allows it. An update of Mio keeps your voices.

## Family modes

Tick the people who start each mode, by voice, by camera or both. A mode ends when the person has not been recognized for the number of seconds you set. Child mode always comes first; choose the ID of a suitable outfit so that the avatar changes by itself. The second mode is free: name it, choose its people and write its personality.

## When something does not work

- Mio starts even if something is missing: the chat says what does not work and which page corrects it. These messages are not kept in her memory.
- **A graphics card is full**: close other programs using it, or click *Use the recommended setup* in **Advanced › Graphics cards**.
- **She does not hear you**: test the microphone in **Voice capture**, then check the recording on your card.
- **She has no language model**: on the **LLM** page, choose a model and click **Load the model**, then **Save + Reload**. LM Studio opens with Mio and closes with her.
- Errors are in `src/logs` in the installation folder. They never contain your conversations. For a detailed trace, set `"detailed_logs": true` in `src/settings/components/logging.json`, reproduce the problem, then set it back to `false`: the detailed files do contain your conversations.

## Update and uninstall

Close Mio, run the new installer and choose the same folder: settings, texts and memories are kept. Version 0.1 uses different settings; install this version in another folder.

*Uninstall Mio*, in the Start menu, deletes the folder with your settings and memories after asking you. LM Studio, Mio Avatar and other programs stay.
