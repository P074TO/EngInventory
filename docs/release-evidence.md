# Windows build and release checklist

## Build on Windows

Use an x64 Windows VM with Python 3.11 x64 and Inno Setup 6.3 or newer.
Download the build dependencies while the VM is online. The packaged app
is intended to run offline.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r build\requirements.txt
.\build\build-windows.ps1
```

Run these commands from the repository root. The build script runs the
test suite, generates the PyInstaller folder, and compiles the installer.
If Inno Setup is installed elsewhere, pass its full compiler path:

```powershell
.\build\build-windows.ps1 -Iscc 'C:\Path\To\ISCC.exe'
```

The first output is `dist\EngInventory\EngInventory.exe` with the Qt
libraries and SQL files in the bundle. The installer is
`dist\installer\EngInventory_Setup_0.1.0.exe` for the current project
version. The script prints its SHA-256. Keep the full folder together
when testing the first output.

## Capture clean-VM evidence

| Evidence | What to capture |
| --- | --- |
| Clean environment | Record the Windows edition and architecture. Use a clean snapshot or VM without Python, Git, or developer tools. Disable networking before installing and launching. |
| Installation | Record the installer version, destination in Program Files, Start Menu shortcut, and launch checkbox. Record any SmartScreen prompt you encounter. |
| First run | Capture the locked catalog and Create Admin dialog. Verify that runtime data is under `%LOCALAPPDATA%\EngInventory`. |
| End-to-end | Add an item with a real JPG or PNG. Check both photo views, borrow and return it, export CSV, and exercise backup and restore with sample data. |
| Reliability | Confirm a second launch is blocked. Exit, reopen, and record startup time on the clean VM. |
| Uninstall | Remove the app from Windows Settings and verify that the local database and photos are retained. |

Use the evidence to finalize the installation instructions and report.
A smoke run on the build VM and an install on a clean VM are separate
checks.

## Prepare the GitHub Release

1. Push the commit used to build the verified installer.
2. Use **Releases → Draft a new release**. Create a version tag such as
   `v0.1.0` on the built commit. GitHub also supplies the tagged source
   archive.
3. Attach the installer as a release asset. Include the target platform,
   SHA-256, and clean-VM result in the release notes.
4. Review the bundled dependencies and include their distribution notices,
   license texts, and any required corresponding source provision before
   distributing the binary. See [Qt’s open-source licensing FAQ](https://www.qt.io/faq/qt-open-source-licensing).
5. Publish once the build and assets are ready. See [GitHub release management](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository).

The PyInstaller and Inno Setup definitions are kept in `build/`. Generated
files in `dist/` stay outside Git.
