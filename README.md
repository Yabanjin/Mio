# Mio Chat App

**A desktop companion you talk to: she listens, remembers, answers aloud and moves her own avatar. On your PC, or with the online model of your choice.**

Windows 10/11 · English and French interface · speaks English, French and Japanese · free

**Designed by Yaban, coded by Claude.** The first versions were written with GPT. Claude, Anthropic's AI, has since taken over the whole code and made every improvement listed below.

**[Download](#download)** · [What's new](#whats-new) · [Avatar and French voice](#mio-avatar-and-the-french-voice) · [Install](#install) · [User guide](USER-GUIDE.md) · [Report a bug](#found-a-bug) · [Project history](#project-history)

<a href="https://www.youtube.com/watch?v=zDr2kykRyF4"><img src="images/examples/mio-video.jpg" alt="Watch Mio on YouTube" width="100%"></a>

**[▶ Watch the video: Yaban talks with Mio](https://www.youtube.com/watch?v=zDr2kykRyF4)**, here with the Mio Avatar application.

![Mio avatar and chat window](images/examples/mio-chat-and-avatar.png)

*The video and the screenshot show a customized installation and an earlier version of the interface.*

## What Mio does

- **Everything by voice.** Wake her, ask, interrupt her or put her to sleep without touching the keyboard. Typing works too.
- **Local or online, your choice.** Her language model runs on your PC with LM Studio, or online: your ChatGPT plan, a Gemini, OpenAI, Claude, OpenRouter or OpenCode key, or any compatible server.
- **GPT and Gemini as guests.** They can join as separate assistants, each with a voice, a personality and a memory of its own.
- **A real memory.** Conversations are summarized by day, week, month and year, and the right memory comes back when you mention it. You can read, correct or delete every memory.
- **She knows who is speaking.** Recognition by voice and, if you want, by camera. Each person has a card and can have their own way of being spoken to.
- **Family modes.** A child mode with a safe outfit and suitable subjects, and a second mode for the person you choose.
- **Pictures.** Paste a photo or a screenshot in the chat and ask about it.
- **Her avatar.** With [Mio Avatar](#mio-avatar-and-the-french-voice), a separate application, she changes outfit and pose when you ask.

## What's new

Since the version of 13 November 2026:

- **Ready in one window.** *Quick setup* asks for your name, your voice, the language model and the microphone, tests the connection, then starts Mio.
- **One installer for both languages.** English and French are in the same program and change with one click. Updating keeps your settings and memories.
- **Eight ways to run her mind.** LM Studio, opened and loaded for you, your ChatGPT plan without any key, Gemini, OpenAI, Claude, OpenRouter, OpenCode, or another compatible server.
- **Pictures she remembers.** Mio writes herself a short description of each picture you send, so you can still talk about it several messages later, even after a restart.
- **A long-term memory.** Summaries by day, week, month and year, a search that finds the right moment again, and a page to read, correct or delete what she knows.
- **Voice changer included.** No other program to install: three character voices come with Mio, and you can import your own RVC voices.
- **A new French voice engine.** French now uses the same engine as English and Japanese, and accepts other voices.
- **Her avatar follows the conversation.** Mio Avatar moves its lips with her voice and changes outfit and pose on request.
- **She keeps going.** When a service fails, Mio says so in the chat and continues without it.
- **Settings rewritten.** Fewer pages, plain words, an explanation for each field, and a button to restore the original values.

## Mio Avatar and the French voice

Mio Chat is free and complete on its own. Two extras made for it are available on **[Patreon](https://www.patreon.com/cw/Yaban_racing)**:

- **Mio Avatar**, the desktop application that gives her a body: a 3D character above your windows, with lip sync, poses, outfits and dances to the music you play. It accepts your own VRM avatars and connects to Mio Chat by itself.
- **A French voice without a foreign accent**, trained by Yaban for MeloTTS, the speech engine of Mio. Install its file in **Customize › Mio's voice › Install a voice…**. The French voice supplied with Mio works without it.

## Your data

Conversations, memories, voice samples and settings stay on your PC. With an online model, the messages go to the provider you chose; pictures and long-term memory stay off until you turn them on. API keys are kept in Windows Credential Manager, never in a file. The log files hold warnings and errors only, never your conversations.

## Download

**[Mio Setup.exe on Google Drive](https://drive.google.com/drive/folders/1T_UG55MI6s6P-QK2etLTrvDN8R605m0e?usp=sharing)** (4.2 GB). `SHA256SUMS.txt`, next to it, lets you check the file.

## Install

1. Run `Mio Setup.exe` and choose a folder. No administrator rights are needed. The first installation downloads several gigabytes of Python packages.
2. Open **Mio Chat**. *Quick setup* asks for your name, a recording of your voice, the language model and the microphone.
3. Press **Start Mio** and say "Wake up Mio".

To update, run the new installer and choose the same folder: your settings and memories are kept. *Uninstall Mio* removes everything Mio installed.

**Recommended:** an NVIDIA graphics card. For a fully local Mio, 24 GB of video memory in one card, or two cards of 11–12 GB. With an online model, one card is enough for the voice.

**Not included:** language models (choose one in LM Studio), Mio Avatar (on [Patreon](https://www.patreon.com/cw/Yaban_racing)), and the optional camera programs (Agent DVR and a face recognition service).

The [user guide](USER-GUIDE.md) explains every page.

## How it is built

| Folder | Role |
| --- | --- |
| `src/interface` | The window, the settings pages and the launcher of the services |
| `src/MainApp` | The conversation engine: commands, context, language model, speech |
| `src/Whisper Turbo` | Transcription, while you are still talking |
| `src/VoskServer` | Voice commands, always listening and very light |
| `src/SileroVAD`, `src/WebRTC` | Detection of speech and removal of Mio's own voice from the microphone |
| `src/Speechbrain` | Who is speaking |
| `src/MeloTTS` | English, French and Japanese voices, and their optional conversion (RVC) |
| `src/MemoireVectorielle`, `src/MemoryReranker` | Memory: storage, summaries, search and ranking |
| `src/settings/defaults` | Original settings and texts, used by "Restore default settings" |
| `installer` | Installer, launcher and uninstaller, in C# |
| `vendor/MeloTTS` | Source of the speech engine |

Each service runs in its own process and answers on a local address only. The window starts them together in a Windows job, so closing it closes everything, even after a crash. Every turn has a fixed token budget per block (personality, people, memories, conversation), which keeps answers quick on a local model.

[BUILDING.md](BUILDING.md) explains how to run the tests and build the installer.

## Found a bug?

Mio is still being developed, so some bugs may remain. If you find one, please do not hesitate to [report it](https://github.com/Yabanjin/Mio/issues): we will fix it. Say what you did, what happened and what you expected; a screenshot helps. The **Logs** button of the chat window often shows the cause. Never post your API key.

## Project history

Yaban defines what Mio must do, designs how she behaves and how she is used, tests her on real hardware and decides what ships. AI assistants write the code under that direction. Each step stays online and can be opened as it was:

| Version | Coded with | What it brought |
| --- | --- | --- |
| [27 October 2026](https://github.com/Yabanjin/Mio/tree/2b8b5d6) | GPT | First public source: local voice conversation in English |
| [30 October 2026](https://github.com/Yabanjin/Mio/tree/source-2026-10-30) | GPT | GPT and Gemini connections, graphical installers in French and English |
| [13 November 2026](https://github.com/Yabanjin/Mio/tree/source-2026-11-13) | GPT | Settings on several screens, voice and typed commands, optional modules, updates that keep the settings |
| [14 December 2026](https://github.com/Yabanjin/Mio/tree/source-2026-12-14) | Claude | The whole code taken over: [everything listed in What's new](#whats-new) |

The [list of commits](https://github.com/Yabanjin/Mio/commits/main) shows the full history.

## Credits

Yaban is the software designer. The first versions were coded with GPT; Claude (Anthropic) then took over all of the code and made all of the improvements since.

Mio relies on Whisper, Vosk, Silero VAD, SpeechBrain, WebRTC, MeloTTS, RVC, ContentVec, RMVPE, FastEmbed, MicroBoost and LM Studio. Their licenses apply to them.

Voices supplied for the voice changer, free of charge and unmodified. Their terms apply to what you do with them:

- つくよみちゃん公式RVCモデル (CV.夢前黎), © Rei Yumesaki: https://tyc.rei-yumesaki.net/work/software/rvc/ ([terms](https://tyc.rei-yumesaki.net/work/software/rvc/terms/))
- 刻鳴時雨 (CV:丸ころ), 管理者：瓶詰め: https://bindume-chan.booth.pm/items/3640133 (RVC model by [yasyune](https://huggingface.co/yasyune/Shigure_Tokina_RVC))

- [Support Mio on Patreon](https://www.patreon.com/cw/Yaban_racing)
- [Leave a tip on Ko-fi](https://ko-fi.com/yabanjin)
