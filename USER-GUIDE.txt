MIO CHAT APP — USER GUIDE
Updated 13 November 2026

INSTALL OR UPDATE
Run the EN installer and choose the application folder. For an update, close
Mio Chat App and its internal modules, then select the SAME existing folder.
Do not uninstall first. Existing settings, prompts, profiles, memories, API keys,
models and the Python environment are retained. Missing settings are added;
existing choices are not reset. Unchanged dependencies are checked and reused.
Internet is needed when Python dependencies must be installed or updated.
External applications and their models are configured separately.
The desktop shortcut is Mio Chat; the chat title shows the installed build.

FIRST START
Open Mio Chat, then Customize. General is the first settings page.
Choose the modules you need, configure them in the pages bearing their names,
save, and click Start. Opening the chat or settings alone does not load models.
There is no Quick setup profile menu.

GENERAL: MODULE SWITCHES
Local enabled and modules contains these independent choices:
- Local LLM enabled: allows local conversation through LM Studio. Off prevents
  local model loading and local vector-memory startup. It does not turn off
  the microphone, camera or speech output; use their own switches.
- Voice input: microphone, Whisper, Vosk commands, Silero and WebRTC. Off uses
  typed chat and typed commands and also skips MicroBoost and speaker recognition.
- Speaker recognition: SpeechBrain voice identification. Requires voice input.
  Off still allows transcription; typed author selection remains available.
- Face recognition: Agent DVR, face recognition and facial access checks.
  Off also prevents Insta360 startup. Conversation then needs no camera approval.
- Speech output: reads replies aloud. Off keeps text replies and skips local
  synthesis models and Voice Changer.
- Voice changer: RVC conversion of local or provider speech. Requires speech
  output. Off plays the original synthesized voice.
- Vector memory: local recall and extraction. Requires Local LLM enabled.
  Off preserves stored memories but stops recall and new extraction.
Dependent switches keep their saved values while their parent module is off.
Re-enabling the parent restores those choices. No memories are deleted.
GPT enabled and GEMINI enabled are separate General pages. Enable and configure
at least one online provider when local LLM is off. Several providers may be
enabled together; call the one you want. Online conversations do not use local
vector memory. Online vector memory is reserved for a future upgrade.

CONFIGURE CONNECTIONS
LLM: LM Studio connection, reply model ID, local model loading, GPT/Gemini model
IDs, API keys, speech source, web search, instructions and provider commands.
Use the exact model ID. Local loading settings and the connection model ID must
match when automatic local loading is enabled. Turning automatic loading off
requires a compatible model already loaded in LM Studio; it does not disable
the local module. Use General for that.
Store API keys with the dedicated button; they are kept in Windows Credential
Manager. The connection test checks metadata, not a complete chat/audio turn.
An enabled provider needs its reply model and API key. Provider API speech also
needs its speech model and voice; local speech uses Piper/Melo instead.
API requests may be billed. Selecting Gemini makes one brief preparation request;
it adds no chat message, does not repeat periodically and does not guarantee
a faster first answer.

SETTINGS PAGES
Chat: appearance and automatic replies.
Microphone: input device, level, microphone test and optional MicroBoost launch.
Whisper / Vosk / SpeechBrain / Silero / WebRTC: settings for each named component.
TTS speech output / Piper / Melo: output device, pronunciation and synthesis.
Voice changer: conversion connection, program launch and settings window.
Agent DVR camera / CodeProject.AI faces: camera and face-recognition connections.
Vector memory: local memory settings and extraction instructions.
Startup: Python, resource paths, external program launch and startup timeout.
Module activation belongs in General; component settings belong in its own page.

SAVE AND APPLY
Save stores the current page. Leaving an edited page offers to save changes.
General > Restart with selected modules stops this session's services and starts
the selected set. This also works after Unload.
Reload Mio normally reloads the dialogue engine. If module switches or application
launch settings changed, it performs the full service restart needed to apply them.
Changes to a separately configured server may require restarting that server.
Appearance or interface-Python changes require closing and reopening the chat.
Changes to settings-window visibility are saved automatically. Save does not
itself stop or start services. A module already running independently may remain
open: Mio reuses external services and does not take ownership of unrelated apps.

MICROPHONE AND EXTERNAL SETTINGS WINDOWS
Select a direct microphone, or CABLE Output if VB-CABLE/MicroBoost is configured.
MicroBoost is optional; its launch checkbox is under Microphone. Its own window
controls gain and routing. Test microphone checks levels; Stop test closes only
the MicroBoost instance opened by that test, not a pre-existing one.
Wait for Mio to load before opening Voice Changer, MicroBoost or Agent DVR settings.
Open settings does not change the saved visibility checkbox. That checkbox controls
automatic display at startup, and an inactive module does not open automatically.
Use Save/Apply in the external application if required, then Reload Mio to close
or hide its settings window. The saved visibility checkbox remains unchanged.
Do not use X to close these settings windows; the native Voice Changer X may also
stop its server. Voice Changer uses a dedicated Edge window, Agent DVR a Chrome
window; ordinary browser windows are not closed by these controls.
If you do not use Insta360 software, disable its launch and select your camera
directly in Agent DVR. Turning face recognition off also prevents Insta360 launch.

CONVERSATION
Use the configured voice commands or type them in chat. EN defaults include
"wake up Mio", "wake up GPT", "wake up Gemini", "stop" and "go to sleep".
Call a provider directly even from Sleep mode. It must be enabled and configured.
A Mio wake selects local Mio; with local disabled, call GPT or Gemini explicitly.
Stop interrupts the response without changing provider. Sleep works with every
provider, including during speech. The command panel shows the active commands.
Facial access rules apply only when face recognition is enabled. You can choose
the typed-message author and copy/paste descriptions and messages.
Each provider has its own history. Personal settings are not part of the installer.

START, UNLOAD, CLOSE AND LOGS
Start loads the selected services. Unload stops the dialogue engine and releases
the local LLM while retaining other services for faster resumption. It is not a
full shutdown of all models. Start resumes, or rebuilds the services if the
module/launch settings changed while unloaded.
Closing Mio stops the processes owned by that session and unloads the local model
it loaded. Independently running external services remain available.
Logs are accessible through Logs and in data/logs. If startup fails, inspect the
named service and its log. Do not start two Mio sessions using the same ports.

MIO AVATAR AND EXTERNAL APPLICATIONS
Mio Avatar has a separate installer. Mio Chat can discover and launch the installed
avatar through its bridge. Select Connect Mio Chat in Avatar for speech animation.
Configure external applications, LLM weights, audio drivers, VB-CABLE and MicroBoost
separately. Typical ports: LM Studio 1234, Agent DVR 8090, CodeProject.AI 32168,
Voice Changer 18000. Internal service ports must match the values required by Mio.
EN supplies English interface/command defaults; FR supplies French defaults.
Updating keeps existing commands and Vosk settings, including your custom language
choices. It does not automatically convert an existing installation's settings.

UNINSTALL
Use Uninstall Mio from Start or Windows Installed apps. Uninstall removes this
installation's local data and saved GPT/Gemini credentials after confirmation.
External applications and other installations are kept. Do not uninstall to update.

KEYBOARD AND EDITABLE COMMANDS
Enter sends the chat message; Shift+Enter inserts a new line. The keypad Enter
key also sends. Keyboard shortcuts apply only to the chat input, not descriptions.
Voice and typed commands use the SAME editable lists: Vosk keywords for wake,
stop, sleep and mode-exit commands; LLM / Switch commands for GPT and Gemini.
Use one complete command per line. Save and Reload Mio to apply changes.
Accents, case and punctuation are normalized. A provider name inside an ordinary
sentence is not a command. Add any preferred spelling to the list; removing it
removes it for both inputs. The active commands appear in the chat command panel.
With local disabled and no provider selected, the status shows No provider selected.
Call a configured GPT/Gemini command to select that provider directly from sleep.
