# Windows release evidence checklist

Status as of November 26, 2026 (Philippine time). The source app and tests ran on macOS ARM64. Windows packaging and clean-VM execution are pending.

| Evidence | What to capture |
| --- | --- |
| Build files | Save the PyInstaller folder-mode spec and Inno Setup script under `build/`. Include `schema.sql`, `demo_seed.sql`, and `demo_layout.json` as package data alongside the source modules. |
| Clean environment | Record the Windows edition and architecture. Start from a clean VM or snapshot with no Python, Git, or developer tools. Disable networking for the runtime check. |
| Installation | Record the installer name and version, install directory in Program Files, Start Menu shortcut, and launch checkbox. Record any SmartScreen prompt observed. |
| First run | Capture the locked initial catalog and Create Admin. Verify the database and runtime paths under `%LOCALAPPDATA%\EngInventory`. |
| End-to-end | Add an item with a real JPG or PNG, check table/detail photos, run a borrow/return, export CSV, and exercise backup and restore with demo data. |
| Reliability | Confirm a second production launch is held by the lock. Exit and reopen. Measure startup on the clean VM and log the result. |
| Uninstall | Remove the application from Windows Settings. Confirm what happens to the local database and photos. Document retention with the actual installer behavior. |

Add the installer, build scripts, and real evidence before final submission. A Windows smoke run on the build machine and a clean-VM install are separate checks.
