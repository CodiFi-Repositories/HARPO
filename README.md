# HARPO 3.6.0

**HARPO** is a local, encrypted password locker for project **servers** and **apps** (Keycloak, ArgoCD, Redis, ClickHouse, databases and others).

The name is short for **Harpocrates**, the Greek god of silence, secrecy and confidentiality.

- **Works fully offline.** The app has no network code at all, and there is no server.
- **Strong encryption.** Data is protected with AES-256-GCM, and the master password is protected with scrypt.
- **One click to copy.** Clicking any IP, username or password copies it, and the clipboard is cleared after 20 seconds.
- **IPs are hidden.** Private and public IPs show as `••••••••••`. The eye button shows them for 30 seconds; clicking still copies the real IP.
- **Fingerprint / face unlock.** Windows Hello or Touch ID, offered only when the computer has the hardware.
- **Secure hand-over.** Projects move between people with a one-time receive code that expires after 15 minutes.
- **Auto-lock.** The app locks itself after a time you choose (default 30 minutes, maximum 16 hours), and always when you lock the computer (Win+L / Ctrl+Cmd+Q) or it goes to sleep.
- **Looks the same in light and dark mode.**
- **Notes and modules as bullet points:** press Enter for a new point.
- **Delete a whole project:** right-click it in the left panel → **Delete project…**, type its name, then confirm with the master password or fingerprint / face.

> HARPO was called **KeyLocker** up to version 3.5.5. See [Upgrading from KeyLocker](#upgrading-from-keylocker).

![HARPO main screen](docs/images/main-dashboard.png)

| Fingerprint / face unlock | Find where a module runs |
|---|---|
| ![Fingerprint unlock](docs/images/fingerprint-unlock.png) | ![Search](docs/images/search.png) |

*Screenshots use made-up example data.*

## Documentation

- **[Functional PRD and user guide (PDF)](docs/HARPO-3.6.0-Functional-PRD.pdf)**: requirements with IDs, security principles, and a step-by-step guide with screenshots for Windows and Mac.
- This README: installing, sharing with colleagues, everyday use and building from source.

---

## Installing

Download the file for your computer from the **Releases** page:

| File | For |
|---|---|
| `HARPO-3.6.0.exe` | Windows 10 / 11 |
| `HARPO-3.6.0-mac-apple-silicon.dmg` | Macs with M1, M2, M3 or M4 |
| `HARPO-3.6.0-mac-intel.dmg` | Older Intel Macs |

Nothing else (such as Python) has to be installed.

### Windows
HARPO for Windows is **one file**, with Python and everything else it needs packed inside it.
1. Create a folder such as `C:\Apps\HARPO` and put `HARPO-3.6.0.exe` in it. Don't run it from Downloads or from inside a zip.
2. Double-click it. If a blue *"Windows protected your PC"* box appears, click **More info → Run anyway**. This is needed only the first time, because the app is not code-signed.
3. While it's open, right-click its taskbar icon and choose **Pin to taskbar**.
4. Starting takes 2–3 seconds, because the app unpacks itself each time.
5. To update, replace the file with the new version (unpin the old one first). To remove HARPO, delete the file. Your vault is kept either way.

### Mac
The app is not signed by Apple, so macOS blocks it the first time ("Apple could not verify…"). Put the `.dmg` in **Downloads**, open **Terminal** (Cmd + Space → Terminal) and paste these lines. For an Intel Mac, use `intel` instead of `apple-silicon` in the first two lines.

```
xattr -c ~/Downloads/HARPO-3.6.0-mac-apple-silicon.dmg
hdiutil attach ~/Downloads/HARPO-3.6.0-mac-apple-silicon.dmg
sudo cp -R /Volumes/HARPO/HARPO.app /Applications/
hdiutil detach /Volumes/HARPO
sudo xattr -cr /Applications/HARPO.app
sudo codesign --force --deep --sign - /Applications/HARPO.app
open /Applications/HARPO.app
```

Enter your Mac login password when asked; nothing is shown while you type it. After this, HARPO opens normally from Launchpad.

Share the `.dmg` file itself. Never send the `HARPO.app` folder through Windows or a zip made on Windows, because that damages it.

### Sharing HARPO with a colleague
1. Send them the link to this repository's **Releases** page, or the `.exe` / `.dmg` file itself (Drive, Teams, Slack or AirDrop; email often blocks these files).
2. They follow the **Windows** or **Mac** steps above.
3. They create **their own** master password. Each person has their own vault; HARPO has no shared server.
4. To give them your servers and apps, use **Handing over projects** below. Never send your vault file or your master password.

---

## Using HARPO

### First start
Choose a **master password** (at least 8 characters). It cannot be recovered, so keep it safe.

### Fingerprint / face unlock
On computers with a fingerprint reader, a Windows Hello face camera or Touch ID, HARPO asks **once**, right after the first sign-in, whether to unlock with fingerprint or face.
- **Turning it on later:** **File → Windows Hello unlock…** (Windows) or **File → Touch ID unlock…** (Mac).
- **Make it the default:** in that window, click **Make it the default**. The fingerprint / face popup then appears by itself, with no button to click.
- **If it doesn't work:** the master password field appears right below, and **Use master password instead** is always there.
- **Master password:** needed again only every 14 days.
- **Mac (free version):** the unlock key is kept in your Mac login keychain. Someone who knows your Mac login password could read it, so keep that password private.

### Handing over projects (example: Employee A gives a project to Employee B)
1. **Employee B:** File → **Receive from another HARPO…**. Copy the code and send it to Employee A (chat is fine; the code alone opens nothing). Keep the window open.
2. **Employee A:** File → **Send projects to another HARPO…**. Tick the projects, paste Employee B's code, enter your own master password, and save the `.kltransfer` file. Send the file to Employee B.
3. **Both:** compare the 5 **check words**. If they differ, do not import.
4. **Employee B:** click **Choose the transfer file…** within 15 minutes, then choose what to import.

The receive code is destroyed after the import, after 15 minutes, after 3 wrong files, or when the window is closed or HARPO locks. After that, **every copy of the file is unreadable forever**, for everyone, including the sender. Changing the computer's date or time does not extend the 15 minutes.

### Where the data is stored
- **Windows:** `%APPDATA%\HARPO\servers.klv`
- **Mac:** `~/Library/Application Support/HARPO/servers.klv`

You can back up this file anywhere; it stays encrypted. **Help → Where is my data?** shows the exact path.

Automatic copies in the same folder:
- `servers.klv.bak`: the version before your last change.
- `backups/servers-YYYY-MM-DD.klv`: one per day, newest 5 kept.

### Upgrading from KeyLocker
On its first start, HARPO **copies** the old KeyLocker data folder (`%APPDATA%\KeyLocker` or `~/Library/Application Support/KeyLocker`) to the new HARPO folder. That includes your vault, backups, settings and fingerprint setup. Sign in with your existing master password.

The old folder is left untouched as an extra backup. Delete it yourself once HARPO works. HARPO and KeyLocker 3.5.x can still exchange `.kltransfer` files.

---

## Security model

- No network access: the app contains no networking code, update checks, telemetry or scripting.
- Vault: AES-256-GCM. The key comes from the master password via scrypt (N = 2^17, r = 8, p = 1). The file header is authenticated.
- Transfers: a one-time X25519 key pair on the receiver's side, HKDF-SHA256 and AES-256-GCM. The receiver's secret key exists only in memory.
- Clipboard is cleared after 20 seconds; the app locks on idle, computer lock and sleep.
- The security does not depend on the source code being secret. Anyone can read this code; without the master password, a vault file cannot be opened.

---

## Building from source

### With GitHub Actions (Windows + Mac)
Open the **Actions** tab → **Build HARPO installers** → **Run workflow**. To publish a **Release** with download links, push a tag:
```
git tag v3.6.0
git push origin v3.6.0
```

### On your own computer
Both need **Python 3.11 or newer** from python.org. Python is needed only for building.
- **Windows:** double-click `build_windows.bat`. The result is `release\HARPO-3.6.0.exe`.
- **Mac:** run `bash build_mac.sh`. The result is `dist/HARPO-3.6.0-mac-<arch>.dmg`.

### Rules for future versions (so updates never lose data)
- Never change the `.klv` file header or the fixed protocol labels in `vault.py`, `transfer.py` and `biometric.py`.
- Add data-model changes as a new step in `Vault._migrate` and raise `DATA_VERSION`.
- An older app must refuse a newer vault (this is already built in), never rewrite it.
