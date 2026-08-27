# Windows installation and `.trc` files

The recommended Windows distribution is the versioned setup executable. It
contains Python and Tk, installs for the current user without administrator
rights, adds Start menu shortcuts, and registers HSLViewer as a handler for
`.trc` files.

## Install on another computer

1. Copy or download `HSLViewer-<version>-windows-x64-setup.exe` and the matching
   `SHA256SUMS.windows.txt` from the trusted release or workflow artifact.
2. Verify the checksum when the files were transferred through an untrusted
   channel:

   ```powershell
   Get-FileHash -Algorithm SHA256 .\HSLViewer-*-setup.exe
   Get-Content .\SHA256SUMS.windows.txt
   ```

3. Double-click the setup executable and leave **Choose HSLViewer as the
   default app for .trc files** selected.
4. Setup opens HSLViewer's page in Windows Default Apps. Select `.trc`, then
   choose HSLViewer if Windows asks for confirmation.

After that, double-clicking a `.trc` file opens it directly in HSLViewer. The
target computer does not need Python or the source repository.

Windows protects existing user-selected defaults. An ordinary desktop installer
can register HSLViewer and open the correct Settings page, but it must not bypass
the user's confirmation by rewriting the protected `UserChoice` value. If `.trc`
has no existing choice, Windows may select the only registered handler or prompt
the first time a trace is opened.

The current private candidate is not code-signed. Windows SmartScreen may show
an unknown-publisher warning; verify the SHA-256 checksum and provenance before
choosing **More info > Run anyway**. A public distribution should be signed.

## Portable option

`HSLViewer-<version>-windows-x64-portable.zip` runs without installation after
it is extracted. Launch `HSLViewer.exe` from the extracted `HSLViewer` folder.
The portable archive intentionally does not modify file associations.

## Silent deployment

Setup can install unattended for the current user:

```powershell
.\HSLViewer-0.2.0-dev.0-windows-x64-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

Silent setup registers HSLViewer as an available `.trc` handler but does not
open an interactive Settings window. The signed-in user can confirm the default
later with:

```powershell
Start-Process "ms-settings:defaultapps?registeredAppUser=HSLViewer"
```

## Build the Windows artifacts

Run the build on 64-bit Windows with Python 3.10 through 3.13:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_windows_release.ps1 -Python .\.venv\Scripts\python.exe -Bootstrap
```

`-Bootstrap` installs the pinned Python build dependency and, when needed, the
official Inno Setup 6 package through `winget`. The command then creates a
PyInstaller one-directory application, a portable ZIP, a per-user setup EXE,
and `SHA256SUMS.windows.txt` under `dist\windows`.

For an already prepared build environment, omit `-Bootstrap`. Use
`-IsccPath C:\path\to\ISCC.exe` for a nonstandard Inno Setup installation or
`-PortableOnly` when an installer is intentionally not required.

The manual **Build release candidate artifacts** workflow performs the same
Windows build, verifies an install/open-command/uninstall cycle, and retains the
artifacts without publishing a tag or GitHub Release.
