"""Windows 单文件构建。校验与启动测试完成后才发布。"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from ChargeScope import AUTHOR, REPOSITORY, __version__

ROOT = Path(__file__).resolve().parent
NAME = "ChargeScope.exe"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest().upper()


def version_details(value=None):
    text = str(value if value is not None else __version__).strip().lstrip('vV')
    if not re.fullmatch(r'\d+\.\d+\.\d+', text):
        raise ValueError('发布版本必须采用 MAJOR.MINOR.PATCH 格式，例如 V1.1.0。')
    parts = tuple(int(part) for part in text.split('.'))
    if any(part > 65535 for part in parts):
        raise ValueError('版本号各段必须在 0 至 65535 之间。')
    return {'pep': text, 'display': f'V{text}', 'tag': f'v{text}', 'parts': parts}


def version_resource(value=None):
    info = version_details(value)
    parts = info['parts']
    fixed = (*parts, 0)
    values = {
        'CompanyName': AUTHOR,
        'FileDescription': f"ChargeScope {info['display']} - GB/T 27930.2-2024 Offline Analyzer",
        'FileVersion': '.'.join(map(str, fixed)),
        'InternalName': 'ChargeScope',
        'LegalCopyright': f'Copyright (C) 2026 {AUTHOR}. MIT License.',
        'OriginalFilename': NAME,
        'ProductName': 'ChargeScope',
        'ProductVersion': info['display'],
    }
    lines = ['VSVersionInfo(',
             f'  ffi=FixedFileInfo(filevers={fixed}, prodvers={fixed}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0,0)),',
             '  kids=[StringFileInfo([StringTable("040904B0", [']
    for key, value in values.items():
        lines.append(f'    StringStruct({key!r}, {value!r}),')
    lines += ['  ])]), VarFileInfo([VarStruct("Translation", [1033, 1200])])]', ')']
    return '\n'.join(lines) + '\n'


def verify_version_info(binary, value=None):
    """确认 Windows 资源表中的版本、产品和版权信息来自同一版本来源。"""
    import pefile

    pe = pefile.PE(str(binary))
    strings = {}
    for group in getattr(pe, 'FileInfo', []) or []:
        for entry in group:
            for table in getattr(entry, 'StringTable', []) or []:
                for key, raw_value in table.entries.items():
                    strings[key.decode('utf-8', 'replace')] = raw_value.decode('utf-8', 'replace').rstrip('\0')
    pe.close()
    info = version_details(value)
    expected = {'FileVersion': '.'.join(map(str, (*info['parts'], 0))),
                'ProductVersion': info['display'], 'CompanyName': AUTHOR, 'ProductName': 'ChargeScope'}
    for key, value in expected.items():
        if strings.get(key) != value:
            raise RuntimeError(f'EXE 版本资源不正确：{key}={strings.get(key)!r}，期望 {value!r}')
    return strings


def publish(binary, directory):
    """只提交一个已通过验证的 EXE。与已有文件冲突时单独发布。"""
    sha = digest(binary)
    dest = directory / NAME
    if directory.exists():
        if directory.is_dir() and not directory.is_symlink():
            contents = list(directory.iterdir())
            if not contents:
                binary.rename(dest)
                return dest
            if contents == [dest] and dest.is_file() and not dest.is_symlink() and digest(dest) == sha:
                return dest
        alternate = directory.with_name(f"{directory.name}-{sha[:12]}")
        if alternate.exists():
            target = alternate / NAME
            if (alternate.is_dir() and not alternate.is_symlink() and list(alternate.iterdir()) == [target]
                    and target.is_file() and not target.is_symlink() and digest(target) == sha):
                return target
            raise FileExistsError(f"发布位置已被占用，原内容已保留。{alternate}")
        directory = alternate
    binary.parent.rename(directory)
    return directory / NAME


def checksum_file(path, base):
    return f'{digest(path)}  {path.relative_to(base).as_posix()}'


def package_release(binary, directory=None, value=None):
    """把已验证 EXE 和用户离线回放所需文件打成可公开下载的版本归档。"""
    info = version_details(value)
    default = version_details('1.0.0')
    directory = directory or ROOT / 'release'
    directory.mkdir(parents=True, exist_ok=True)
    base = f"ChargeScope-{info['display']}-Windows-x64"
    archive = directory / f'{base}.zip'
    required = [binary, ROOT / 'README.md', ROOT / 'LICENSE', ROOT / '演示流程.blf',
                ROOT / '27930_2024_MIX_V2.dbc']
    missing = [path for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError('发布包缺少文件：' + '、'.join(map(str, missing)))
    with tempfile.TemporaryDirectory(prefix='.cs-release-', dir=ROOT) as stage:
        staged = Path(stage)
        package = staged / base
        package.mkdir()
        shutil.copy2(binary, package / NAME)
        for name in ('README.md', 'LICENSE', '演示流程.blf', '27930_2024_MIX_V2.dbc'):
            shutil.copy2(ROOT / name, package / name)
        shutil.copytree(ROOT / 'docs', package / 'docs')
        if info['pep'] != default['pep']:
            replacements = [(default['display'], info['display']), (default['tag'], info['tag']),
                            ('1.0.0.0', '.'.join(map(str, (*info['parts'], 0)))), ('1.0.0', info['pep'])]
            for document in package.rglob('*.md'):
                content = document.read_text(encoding='utf-8')
                for old, new in replacements:
                    content = content.replace(old, new)
                document.write_text(content, encoding='utf-8')
            old_note = package / 'docs' / '发布说明-V1.0.0.md'
            if old_note.exists():
                old_note.rename(old_note.with_name(f"发布说明-{info['display']}.md"))
        files = sorted((path for path in package.rglob('*') if path.is_file()), key=lambda path: path.as_posix())
        (package / 'SHA256SUMS.txt').write_text('\n'.join(checksum_file(path, package) for path in files) + '\n', encoding='utf-8')
        temporary = staged / archive.name
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as output:
            for path in sorted(package.rglob('*')):
                if path.is_file():
                    output.write(path, (Path(base) / path.relative_to(package)).as_posix())
        os.replace(temporary, archive)
    sidecar = directory / f'{archive.name}.sha256'
    sidecar.write_text(f'{digest(archive)}  {archive.name}\n', encoding='utf-8')
    return archive, sidecar


def build(replace_dist=False, value=None):
    info = version_details(value)
    if sys.platform != "win32" or sys.version_info < (3, 10) or sys.maxsize < 2**32:
        raise RuntimeError("需要 64 位 Windows 和 64 位 Python 3.10 或更高版本。")
    if not __debug__:
        raise RuntimeError("请关闭 Python 优化选项，确保归档校验可以运行。")
    print("[1/4] 核验离线构建环境、图标及 MIX V2", flush=True)
    try:
        import PyInstaller
        import PySide6.QtWidgets
        import xlsxwriter
        from ChargeScope.dictionary import FILE, HASH
        from ChargeScope.logs import V2_FILE, v2_bytes
        from verify_windows import verify
    except ImportError as exc:
        raise RuntimeError(f"构建环境不完整。{exc}\n请在项目虚拟环境安装 requirements-dev.txt 中的依赖。") from exc
    print(f"ChargeScope {info['display']} · Git 标签 {info['tag']}")
    print("Python", sys.version.split()[0], "· PyInstaller", PyInstaller.__version__,
          "· PySide6", PySide6.__version__)
    entry = ROOT / "ChargeScope" / "app.py"
    icon = entry.with_name("ChargeScope.ico")
    if not entry.is_file() or not icon.is_file():
        raise FileNotFoundError("请将一键编译脚本放在包含 ChargeScope 源码和图标的工程目录。")
    if digest(FILE) != HASH:
        raise ValueError(f"MIX V2 校验失败。{FILE}")
    v2_hash = hashlib.sha256(v2_bytes()).hexdigest().upper()
    print(V2_FILE, "UTF-8", v2_hash)
    with tempfile.TemporaryDirectory(prefix=".cs-", dir=ROOT) as stage:
        temp = Path(stage)
        bundle = temp / "single"
        env = os.environ.copy()
        env.update(PYINSTALLER_CONFIG_DIR=str(temp / "cache"), PYTHONDONTWRITEBYTECODE="1",
                   PYTHONHASHSEED="0", PYTHONUTF8="1")
        # 未修改源码时使用相同 PE 时间戳，方便比较连续两次编译结果。
        files = [*entry.parent.glob("*.py"), icon, FILE]
        env["SOURCE_DATE_EPOCH"] = str(int(max(p.stat().st_mtime for p in files)))
        print("[2/4] 编译 ChargeScope 单文件程序，请稍候…", flush=True)
        version_file = temp / "version_info.txt"
        version_file.write_text(version_resource(info['pep']), encoding="utf-8")
        runtime_version = temp / "runtime_version.py"
        runtime_version.write_text(f"import os\nos.environ['CHARGESCOPE_BUILD_VERSION'] = {info['pep']!r}\n", encoding="utf-8")
        env["CHARGESCOPE_BUILD_VERSION"] = info['pep']
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--onefile", "--windowed",
            "--name", "ChargeScope", "--icon", str(icon), "--noupx",
            "--version-file", str(version_file),
            "--runtime-hook", str(runtime_version),
            "--add-data", f"{FILE};.",
            "--workpath", str(temp / "work"), "--specpath", stage,
            "--distpath", str(bundle), str(entry),
        ], cwd=ROOT, env=env, check=True)
        binary = bundle / NAME
        if list(bundle.iterdir()) != [binary] or not binary.is_file():
            raise RuntimeError("输出目录中应当只有 ChargeScope.exe。")
        resource = verify_version_info(binary, info['pep'])
        print(f"EXE 版本资源：{resource['ProductVersion']} / 文件版本 {resource['FileVersion']} / {resource['CompanyName']}")
        print("[3/4] 检查内嵌资源，并在隔离目录启动示例和 BLF 回放", flush=True)
        verify(temp, binary, check_source=False)
        if digest(FILE) != HASH or digest(V2_FILE) != v2_hash:
            raise RuntimeError("构建期间输入文件发生变化，已停止发布。")
        print("[4/4] 发布单文件程序", flush=True)
        if replace_dist:
            destination = ROOT / "dist"
            if destination.exists():
                if not destination.is_dir() or destination.is_symlink():
                    raise RuntimeError("dist 不是可替换的普通目录。")
                shutil.rmtree(destination)
            binary.parent.rename(destination)
            result = destination / NAME
        else:
            result = publish(binary, ROOT / "dist")
    if result.parent.name != "dist":
        print("dist 中已有不同内容，已保留原文件并使用独立发布目录。")
    print(f"编译成功，发布目录只含一个文件。\n{result}\nSHA-256  {digest(result)}", flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true", help="完成时不打开发布目录")
    parser.add_argument("--release", action="store_true", help="同时生成带版本号的 Windows x64 发布压缩包和 SHA-256")
    parser.add_argument("--replace-dist", action="store_true", help="清理旧 dist 并用本次已验证 EXE 替换")
    parser.add_argument("--version", action="store_true", help="只显示版本、标签和仓库地址")
    parser.add_argument("--version-number", metavar="VERSION", help="指定本次构建版本，格式 X.Y.Z 或 VX.Y.Z")
    parser.add_argument("--normalize-version", metavar="VERSION", help="规范化版本号后只输出 VX.Y.Z")
    parser.add_argument("--default-version", action="store_true", help="只输出来源默认的 VX.Y.Z 版本")
    args = parser.parse_args()
    if args.default_version:
        print(version_details()['display'])
        raise SystemExit(0)
    if args.normalize_version is not None:
        try:
            print(version_details(args.normalize_version)['display'])
            raise SystemExit(0)
        except ValueError as error:
            print(error,file=sys.stderr)
            raise SystemExit(2)
    selected=version_details(args.version_number)
    if args.version:
        print(f"ChargeScope {selected['display']} · {selected['tag']} · {REPOSITORY}")
        raise SystemExit(0)
    try:
        artifact = build(args.replace_dist,selected['pep'])
        if args.release:
            print("[发布] 生成版本归档和 SHA-256", flush=True)
            archive, sidecar = package_release(artifact,value=selected['pep'])
            print(f"Release  {archive}\nChecksum {sidecar}\nSHA-256  {digest(archive)}", flush=True)
    except (Exception, KeyboardInterrupt) as error:
        print(f"\n编译未完成。{type(error).__name__} {error}", file=sys.stderr)
        sys.exit(1)
    if not args.no_open:
        try:
            os.startfile((archive.parent if args.release else artifact.parent))
        except OSError:
            print(f"请打开发布目录 {artifact.parent}")
