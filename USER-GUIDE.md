# Mio Chat App: user guide

Every page of **Customize** explains its fields. This guide gives the order to do things and what is worth knowing.

## First start

1. *Quick setup* opens by itself. Enter your name.
2. Choose your microphone and test it.
3. Record your voice: click **Record**, read the sentences shown, click **Stop**, listen, then **Keep this recording**. Mio answers only the voices she knows.
4. Choose the language model:
   - **LM Studio on this computer**: install LM Studio and download a model first.
   - **ChatGPT plan**: sign in with your ChatGPT account, no key.
   - **Online provider**: the address and the key of a compatible API.
   - Gemini, Claude, OpenRouter and OpenCode have their own entry in **Customize › LLM**.
5. Click **Save**, then **Start**. The first start is the longest.

More recordings, and the other people Mio knows, are in **General › People**.

The 🌐 button switches the interface between English and French at once.

## Talking to Mio

| Say (English) | Say (French) | Effect |
| --- | --- | --- |
| Wake up Mio · Hey Mio | Tais la Mio · Wake up · Réveille toi | Wakes her |
| Stop · Be quiet | Stop · Arrête | Stops her answer, she stays awake |
| Sleep · Go to sleep | Dort · Arrête Mio · Sleep | Puts her to sleep |
| Wake up GPT · Wake up Gemini | Tais la GPT · Tais la Gemini | Calls another assistant |
| Exit child mode | Fin du mode enfant | Ends child mode |

"Sleep" must be said alone; while Mio is talking, it cuts her at once, like "stop". Every command can be changed in **Voice capture**. A new installation starts in English. When you switch the interface to French, all these words switch to French too, and back to English when you switch back; the ones you wrote yourself never change. If Mio is running, click **Save + Reload** so that she uses them.

## Your PC by voice

**★ COMMANDS**, above the message box, opens the list of everything you can say; a click on a line does the same. **Edit** changes the words, the applications and the folders; **+ Application** shows every application of your Start menu. Stars make a short list of favorites. The words follow the interface language, except those you changed.

| Say (English) | Say (French) |
| --- | --- |
| Open chrome on screen two | Ouvre chrome sur écran deux |
| Volume thirty | Volume trente |
| YouTube search … · Google search … | YouTube cherche … · Google cherche … |
| New tab · Close tab two · Scroll down | Nouvel onglet · Ferme onglet deux · Scroll down |
| Screenshot screen one | Capture écran un |
| Message box … · Send message | Zone de texte … · Envoyer |
| Claude message box … · Claude send | Claude zone de texte … · Claude send |

**[Complete guide to voice commands](VOICE-COMMANDS.md)**: every sentence, examples and your own words.

A command that waits for your words can be said in two steps: say "message box", then you have ten seconds to begin. "Stop" cancels it, also right at the end of your sentence when the text was badly heard.

Wait until a command is done before speaking again, most often less than a second: the microphone is closed meanwhile, so that no word of the command goes into the conversation.

Only what is in the list can happen: no file is deleted and no free command is run. The commands of an application work only when it is installed on your PC. The voice must be one Mio knows. Shutting Mio down and a volume above 85 ask first: say "ok" or "no". "Start" loads Mio by voice as soon as the window is open.

## When you talk to somebody else

With a capable model (at least Gemini 3.6 Flash or GPT-6 Sol, **Thinking effort** on **Low**; online, or on your PC with large graphics cards), Mio decides for each spoken sentence whether it is for her. "Not for Mio" then appears beside the sentence. If she can help, she asks to speak: say "go ahead", "not now" or "in ten minutes". A small local model makes more mistakes here. What you type is always for her.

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

## Connecting Mio Avatar

Mio Avatar is a separate application; Mio works without it. When it is installed, there is nothing to configure: Mio opens it when she starts and connects by herself. She then:

- moves its lips with her voice;
- knows the outfits you added in Mio Avatar, and wears the one you ask for or one that suits the conversation;
- takes the poses named in Mio Avatar when she says them;
- keeps to the outfit you chose for child mode.

The two programs talk on this PC only. The code of this connection is in this repository (`src/MainApp/avatar_voice_bridge.py`, `src/MainApp/avatar_commands.py`); the avatars, poses and outfits stay in Mio Avatar. With an online model, the names and descriptions of the outfits are sent with the conversation, so that she can choose.

## Adding a French voice

1. Open **Customize › Mio's voice** and click **Install a voice…**.
2. Choose the `.miovoice` file. Mio checks it and copies it; you can then delete the file.
3. Click **Save + Reload**.

The list on the same page goes back to the included voice, Siwis, or to another installed voice.

## Changing the voices

**Customize › Mio's voice › Voice changer** lists the installed voices, each with its number and its pitch. Give each assistant the number of the voice you want. **Import a voice…** adds a voice you downloaded (RVC), from its `.pth` file or its ZIP; only use voices whose author allows it. An update of Mio keeps your voices.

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
