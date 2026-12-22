"""This will build the windows release
--onedir starts fast and has fewer antivirus false positives thatn --onefile
inno setup will compile installer.iss into the .exe"""

import shutil
import subprocess
import sys
from pathlib import Path

from config import APP_NAME, APP_VERSION

ROOT = Path(__file__).resolve().parent
SEP = ";"   # Pyinstaller --dd-data sepaarator on Windows

def version_file() -> Path:
    v = (APP_VERSION.split(".") + ["0", "0", "0", "0"])[:4]
    t = ", ".join(v)
    text= f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers=({t}), prodvers=({t}), mask=0x3f, flags=0x0,
                        OS=0x40004, fileType=0x1, subtype=0x0, date(0, 0)),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('CompanyName', 'rnaleya'),
            StringStruct('FileDescription', '{APP_NAME}'),
            StringStruct('InternalName', 'Wavvy'),
            StringStruct('OriginalFilename', 'Wavvy.exe'),
            StringStruct('ProductName', '{APP_NAME}'),
            StringStruct('ProductVersion', '{APP_VERSION}')])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
        ])
    """

    p = ROOT / "build" / "version_info.txt"
    p.parent.mkdir(exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p

def main():
    for need in ("assets/hand_landmarker.task", "assets/icon.ico"):

        if not (ROOT / need).exists():
            sys.exit(f"Missing {need}" + ("  (run: python make_icon.py)" if "icon" in need else ""))

    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onedir", "--windowed",
        "--name", "Wavvy",
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--version-file", str(version_file()),
        "--add-data", f"{ROOT / 'assets'}{SEP}assets",
        "--collect-all", "mediapipe",
        "--collect-submodules", "comtypes",
        "--hidden-import", "pystray._win32",
        str(ROOT / "main.py"),
    ]
    subprocess.run(cmd, check=True, cwd=ROOT)

    for name in ("TERMS.txt", "THIRD_PARTY_NOTICES.txt"):
        src = ROOT / name
        
        if src.exists():
            shutil.copy(src, ROOT / "dist" / "Wavvy" / name)
        else:
            print(f"warning: {name} not found.")

    iscc = shutil.which("ISCC") or next(
        (p for p in (r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
                     r"C:\Program Files\Inno Setup 6\ISCC.exe") if Path(p).exists()), None)

    if not iscc:
        print("\nBuilt dist/Wavvy. Install Inno Setup 6 (jrsoftware.org) " 
                "and re-run to create the installer.")
        return

    subprocess.run([iscc, f"/AAppVersion={APP_VERSION}", str(ROOT / "installer.iss")],
                   check=True, cwd=ROOT)
    print("\nInstaller is in installer_output/")


if __name__ == "__main__":
    main()