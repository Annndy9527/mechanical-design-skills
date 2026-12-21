"""Build the offline Windows installer and the two plain skill directories."""
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = "Mechanical-Design-Skills-Windows.zip"
PLAIN = "Mechanical-Design-Skills-Only.zip"


def package(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as out:
        for name, data in sorted(entries.items()):
            item = zipfile.ZipInfo(name)
            item.create_system = 0
            item.external_attr = 0x20
            out.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def collect():
    # This repository uses a positive list of public source files in .gitignore.
    approved = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    entries = {}
    for line in approved:
        if not line.startswith("!/skills/") or line.endswith("/"):
            continue
        name = line[len("!/skills/"):]
        if not re.fullmatch(r"(ug|cad)/([a-z]+/)?[\w-]+\.(md|yaml|py|ps1)", name):
            raise ValueError("Unexpected skill source: " + name)
        file = ROOT / "skills" / name
        if file.resolve() != file or not file.is_file():
            raise ValueError("Missing or linked file: " + name)
        data = file.read_bytes()
        text = data.decode("utf-8")
        if "\x00" in text or re.search(r"(?i)\b[a-z]:[\\/]|-----BEGIN .*PRIVATE KEY-----", text):
            raise ValueError("Review source for machine-specific content: " + name)
        entries[name] = data
    for name in ("ug", "cad"):
        if not re.search(r"(?m)^name: " + name + r"\r?$", entries[name + "/SKILL.md"].decode("utf8")):
            raise ValueError("Invalid skill name")
        entries[name + "/LICENSE"] = (ROOT / "LICENSE").read_bytes()
    return package(entries)


def main():
    source = ROOT / "tools/Installer.cs"
    version = re.search(r'VersionText = "(v\d+\.\d+\.\d+)";', source.read_text(encoding="utf8"))[1]
    compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    release = ROOT / "runtime/release"
    release.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=version + "-", dir=release))
    print(work, flush=True)
    data = collect()
    (work / PLAIN).write_bytes(data)
    subprocess.run([str(compiler), "/nologo", "/noconfig", "/target:winexe", "/platform:anycpu",
                    "/optimize+", "/debug-", "/codepage:65001", "/out:Install.exe",
                    "/r:System.dll", "/r:System.Core.dll", "/r:System.Drawing.dll",
                    "/r:System.Windows.Forms.dll", "/r:System.IO.Compression.dll",
                    "/resource:" + PLAIN + ",skills.zip", str(source)],
                   cwd=work, env={**os.environ, "TEMP": str(work), "TMP": str(work)}, check=True)
    help_text = (
        "Mechanical Design Skills  " + version + "\n\n"
        "1. 完整解压，双击 Install.exe。无需管理员权限、Python 或联网。\n"
        "2. 选择 UG 建模、CAD 出图或两者。核对安装位置，再点“安装所选技能”。\n"
        "3. 在 Codex 输入 $，查找 UG建模 或 CAD出图。若未出现，请重新启动 Codex。\n\n"
        "当前用户默认使用 %USERPROFILE%\\.agents\\skills。已有专用目录时选“自定义技能目录”。\n"
        "仅此项目会在所选项目的 .agents\\skills 下安装。不要把安装程序放进技能目录。\n"
        "同名目录有差异时不会覆盖。停用时请为同版技能选择技能目录之外的同盘备份位置。\n"
        "安装器不会配置 NX、AutoCAD、许可证或 Python 依赖。运行软件前请先看环境说明。\n"
        "https://github.com/Annndy9527/mechanical-design-skills/blob/main/docs/environment.md\n"
    )
    (work / WINDOWS).write_bytes(package({
        "Install.exe": (work / "Install.exe").read_bytes(),
        "README.txt": help_text.replace("\n", "\r\n").encode("utf-8-sig"),
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
    }))
    lines = [hashlib.sha256((work / name).read_bytes()).hexdigest() + "  " + name
             for name in (WINDOWS, PLAIN)]
    (work / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
