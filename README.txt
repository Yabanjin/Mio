MIO
===

Mio is a local digital companion under development, coded by GPT with Yaban as software designer. It supports voice conversations and displays them in a chat window. This repository contains the application source and configuration examples.

How it works
------------
1. The audio services capture speech. WebRTC reduces echo, SileroVAD detects speech, and Vosk recognizes wake, stop, and sleep commands.
2. Whisper transcribes each utterance. The chat shows both provisional and final text.
3. Agent DVR and CodeProject.AI can report who is visible to the camera. SpeechBrain can identify voices after users create voice profiles. These signals select the conversation mode and provide context.
4. Vector memory retrieves relevant facts and stores useful new facts in the background.
5. Mio builds the conversation context for the active mode and calls a dialogue model served by LM Studio. Piper synthesizes French speech, while MeloTTS can handle other languages. VoiceChanger RVC can transform the output voice.
6. The chat interface shows status, transcriptions and replies; technical errors stay in Logs with a generic error reply in chat. It opens before the services, provides customization controls, and starts the services on demand. Closing the window stops the processes launched by that session.

Repository layout
-----------------
src/          Component source code and configuration.
interface/    Desktop configuration and service controls.
scripts/      Shared Python environment setup, launch, and shutdown.
settings/     Configuration examples.
profiles/     Identity-free profile examples.
vendor/       Third-party source used by Mio.
env/          Local Python environment; recreate it on each machine.
cache/        Local dependency and model cache.
data/         Runtime databases, state, and logs.

Development setup
-----------------
Install Python 3.11 and create an environment in env, for example with py -3.11 -m venv env. Then run scripts/installer_env_unique.ps1 to install the dependencies listed in requirements-unified.txt.

Open interface/Launch Mio.vbs (or scripts/Start-Mio.ps1), select Customize, and configure your model paths, external applications and prompts. The launcher and interface code are together in the interface directory. Select Start to load the services. Reload Mio saves settings and reloads the dialogue engine while external services remain running. General > Restart with selected modules applies module changes. Close the window with X to stop it. See USER-GUIDE.txt for details.

Agent DVR, CodeProject.AI, LM Studio and VoiceChanger RVC run as external applications. Already-running services are reused; executable paths can be configured for services Mio should start. The source checkout requires internal model resources separately. Standalone packages bundle available internal speech/recognition/memory models; dialogue models and external applications are supplied separately under their respective licenses.

Standalone FR/EN Windows installers are available separately from Git. Local editions were rebuilt on 30 October 2026; hosted copies are not automatically updated. Full fresh installation and live conversation validation remain pending for the clean build. See README.md for the complete feature guide, download status, API support and module controls, and RELEASE-20261030.md for package verification.

Project language
----------------
English is the reference language for development, UI, prompts and default replies. Conversation languages remain configurable. Voice command recognition requires a matching Vosk model; the English defaults use vosk-model-small-en-us-0.15. See DEVELOPMENT.md for conventions.


SETTINGS AND MODULE WINDOWS
Customize opens on General: whole-module switches are grouped here. Module-specific
settings are under their own names. LLM groups local/GPT/Gemini models, keys,
prompts and switch commands. MicroBoost is under Microphone. Module activation is configured in General. Save/Close/Reload buttons stay visible at the bottom when resizing.
Start Mio and wait until ready before opening external settings. Open MicroBoost,
Voice Changer or Agent DVR settings does not change the saved visibility checkbox.
That checkbox controls the window at startup. Apply changes within the external
app if required, then click Reload Mio to close/hide its settings without stopping
its processing service. Do not close the native Voice Changer window with X.
Selecting Gemini sends one brief background preparation request; it does not add
messages to chat or block questions. It consumes API quota and does not guarantee
faster replies. No periodic keep-alive is sent.
Full options and operation: USER-GUIDE.txt in the Mio installation/source folder.

DIRECT WAKE AND SLEEP
Call the configured Mio, GPT or Gemini wake phrase directly, even in Sleep mode.
GPT/Gemini must be enabled and configured. Existing face-access requirements
still apply when recognition is enabled. Stop interrupts without sleeping.
The configured sleep command works with every provider, including during speech.
In the FR edition: "reveille toi GPT", "reveille toi Gemini" (or Geminy),
and "dort". Commands can also be entered in the chat. A Mio wake selects the local model; explicit provider calls select that provider.

UNINSTALL
Use Uninstall Mio to remove this installation, its local data, shortcuts and
Windows entry. Its saved GPT/Gemini credentials are removed from Windows
Credential Manager. External applications and other Mio installations are kept.
