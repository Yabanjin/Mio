# Building Mio Chat App

You need Windows, Python 3.11 and the .NET Framework 4 compiler included in Windows.

## Tests

```
python -m unittest discover tests
```

They need `requests`, `numpy` and Tk. They start no service and open no window. `test_installer.py` compiles the installer's own classes and tries them on a small package in a temporary folder.

## Run from the sources

Put the models listed in `installer/models.json` in their folders, create `env` with Python 3.11, then install PyTorch and `requirements-unified.txt` as in `installer/PythonEnvironment.cs`. Open the window with:

```
env\Scripts\pythonw.exe src\interface\mio_chat_interface.py
```

Running Mio changes the files of `src/settings` and `src/MainApp`. Do not commit your own settings: the originals are in `src/settings/defaults`.

## Installer

```
python installer/build_package.py --check
python installer/build_package.py
python installer/build_package.py --uncommitted
```

The package holds the committed files and the models, nothing else. The build stops if a source differs from the last commit, so personal settings cannot be shipped. `--uncommitted` packs the present files instead, to try an installer before committing: never publish that one. Recordings, memories and logs are ignored by Git.

The result is `dist/Mio Setup.exe`. Windows does not start a program larger than 4 GB: beyond that, the build also writes `Mio Setup.package`, to keep next to the installer. `SHA256SUMS.txt` lists the checksums.

| File | Role |
| --- | --- |
| `MioSetup.cs` | Window of the installer |
| `EmbeddedPackage.cs` | Reads and checks the package, copies the files, keeps the user's settings |
| `PythonEnvironment.cs` | Python environment and packages |
| `VisualCpp.cs` | Microsoft Visual C++ libraries, when they are missing |
| `Installation.cs` | Marker, running programs and shortcuts of an installation |
| `MioLauncher.cs` | `Mio.exe` |
| `MioUninstall.cs` | `Uninstall Mio.exe` |

## Conventions

- Code, comments and messages in English. Interface texts are translated in `src/interface/locales/fr.json`.
- A setting has one file, one page and one original in `src/settings/defaults`.
- An update never erases or replaces what the user changed, renamed, added or removed. Only the program and the original values never touched may change. Each new setting or file needs a case in `tests/test_installer.py`.
- Nothing personal in the code: names, people and personalities belong to the settings.
