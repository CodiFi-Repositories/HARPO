# PyInstaller build recipe - used by build_windows.bat, build_mac.sh and GitHub Actions
import sys

APP_VERSION = "3.6.0"
icon = "assets/icon.ico" if sys.platform == "win32" else "assets/icon.icns"

if sys.platform == "win32":      # Windows Hello
    hidden = ["winrt.runtime", "winrt.windows.foundation", "winrt.windows.security.credentials",
              "winrt.windows.storage.streams"]
elif sys.platform == "darwin":  # Touch ID
    hidden = ["LocalAuthentication", "Security", "Foundation"]
else:
    hidden = []

a = Analysis(
    ["app/main.py"],
    pathex=["app"],
    datas=[("assets/icon.png", "assets")],
    hiddenimports=hidden,
    excludes=["tkinter", "PySide6.QtNetwork", "PySide6.QtWebEngineCore", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.Qt3DCore", "PySide6.QtSql",
              "PySide6.QtTest", "PySide6.QtDBus",
              # not used by HARPO; they get pulled in only if installed on the build PC
              "numpy", "pandas", "PIL", "matplotlib", "scipy", "IPython", "pytest", "openpyxl"],
)
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    # Mac: a normal HARPO.app bundle (put in a .dmg by build_mac.sh)
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="HARPO", console=False, icon=icon)
    coll = COLLECT(exe, a.binaries, a.datas, name="HARPO")
    app = BUNDLE(coll, name="HARPO.app", icon=icon, bundle_identifier="com.harpo.app",
                 info_plist={"CFBundleName": "HARPO", "CFBundleDisplayName": "HARPO",
                             "CFBundleShortVersionString": APP_VERSION, "CFBundleVersion": APP_VERSION,
                             "NSHighResolutionCapable": True, "LSApplicationCategoryType": "public.app-category.utilities"})
else:
    # Windows: ONE self-contained HARPO.exe. Its own Python, Qt and libraries are packed
    # inside, so nothing has to be installed on the PC and no "_internal" folder can go missing.
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="HARPO", console=False, icon=icon,
              upx=False, runtime_tmpdir=None)
