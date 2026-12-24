#!/usr/bin/env python3
"""
Build relocatable Drox plugin archives for a target desktop platform:
  1. drox-mitmproxy-<platform>.(tar.gz|zip)
  2. drox-frida-<platform>.(tar.gz|zip)      (portable Python 3.12 + frida 17 + frida-tools 14 + java-bridge.js)
  3. drox-plugins-<platform>.(tar.gz|zip)    (two-in-one offline bundle containing mitmproxy/ and frida/)
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path


PBS_TARGETS = {
    'macos-arm64': 'aarch64-apple-darwin-install_only_stripped.tar.gz',
    'windows-x86_64': 'x86_64-pc-windows-msvc-install_only_stripped.tar.gz',
    'linux-x86_64': 'x86_64-unknown-linux-gnu-install_only_stripped.tar.gz',
}

MITM_EXTS = {
    'macos-arm64': 'macos-arm64.tar.gz',
    'windows-x86_64': 'windows-x86_64.zip',
    'linux-x86_64': 'linux-x86_64.tar.gz',
}


def download(url: str, dest: Path) -> None:
    print(f'[download] {url} -> {dest}')
    req = urllib.request.Request(url, headers={'User-Agent': 'Drox-plugins-CI'})
    with urllib.request.urlopen(req, timeout=180) as res, open(dest, 'wb') as out:
        shutil.copyfileobj(res, out)


def resolve_pbs_url(platform_key: str) -> str:
    suffix = PBS_TARGETS[platform_key]
    req = urllib.request.Request(
        'https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest',
        headers={'User-Agent': 'Drox-plugins-CI'},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        rel = json.loads(res.read().decode('utf-8'))
    for asset in rel.get('assets', []):
        name = asset.get('name', '')
        if name.startswith('cpython-3.12.') and name.endswith(suffix):
            return asset['browser_download_url']
    raise RuntimeError(f'Cannot find python-build-standalone 3.12 asset ending with {suffix}')


def extract_any(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    name = archive.name.lower()
    if name.endswith('.zip'):
        with zipfile.ZipFile(archive, 'r') as zf:
            zf.extractall(dest)
    else:
        with tarfile.open(archive, 'r:*') as tf:
            tf.extractall(dest)


def pack_dir(src_dir: Path, out_archive: Path, is_zip: bool) -> None:
    out_archive.parent.mkdir(parents=True, exist_ok=True)
    if out_archive.exists():
        out_archive.unlink()
    if is_zip:
        with zipfile.ZipFile(out_archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for root, dirs, files in os.walk(src_dir):
                for file in files:
                    full = Path(root) / file
                    rel = full.relative_to(src_dir)
                    zf.write(full, rel.as_posix())
    else:
        with tarfile.open(out_archive, 'w:gz', compresslevel=9) as tf:
            for item in sorted(src_dir.iterdir()):
                tf.add(item, arcname=item.name)
    print(f'[pack] {out_archive.name} ({out_archive.stat().st_size / (1024 * 1024):.1f} MB)')


def prune_python(py_root: Path) -> None:
    """Trim stdlib test/GUI/pip bloat to keep the portable Frida runtime lightweight."""
    drop_patterns = [
        'include',
        'share',
        'lib/python3.12/test',
        'lib/python3.12/idlelib',
        'lib/python3.12/tkinter',
        'lib/python3.12/turtledemo',
        'lib/python3.12/ensurepip',
        'lib/python3.12/pydoc_data',
        'Lib/test',
        'Lib/idlelib',
        'Lib/tkinter',
        'Lib/turtledemo',
        'Lib/ensurepip',
        'Lib/pydoc_data',
        'tcl',
        'Doc',
    ]
    for rel in drop_patterns:
        target = py_root / rel
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)

    for cache_dir in list(py_root.rglob('__pycache__')):
        shutil.rmtree(cache_dir, ignore_errors=True)
    for pyc in list(py_root.rglob('*.pyc')):
        try:
            pyc.unlink()
        except OSError:
            pass


def build(args: argparse.Namespace) -> None:
    plat = args.platform
    is_win = plat.startswith('windows-')
    ext = 'zip' if is_win else 'tar.gz'
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix='drox-plugins-') as tmp:
        tmp_path = Path(tmp)
        bundle_root = tmp_path / 'bundle'
        mitm_dir = bundle_root / 'mitmproxy'
        frida_dir = bundle_root / 'frida'
        mitm_dir.mkdir(parents=True)
        frida_dir.mkdir(parents=True)

        # 1. Fetch & verify official mitmproxy standalone binaries
        mitm_ext = MITM_EXTS[plat]
        mitm_archive = tmp_path / f'mitmproxy-{args.mitmproxy_version}-{mitm_ext}'
        mitm_url = f'https://downloads.mitmproxy.org/{args.mitmproxy_version}/{mitm_archive.name}'
        download(mitm_url, mitm_archive)
        extract_any(mitm_archive, mitm_dir)

        dump_name = 'mitmdump.exe' if is_win else 'mitmdump'
        dump_hits = list(mitm_dir.rglob(dump_name))
        if not dump_hits:
            raise RuntimeError(f'mitmdump not found after extracting {mitm_archive}')
        if not is_win:
            for hit in dump_hits + list(mitm_dir.rglob('mitmweb')):
                hit.chmod(hit.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        ver_out = subprocess.check_output([str(dump_hits[0]), '--version'], text=True)
        print(f'[verify mitmproxy] {ver_out.strip()}')

        # 2. Fetch portable Python 3.12 & install Frida 17 + frida-tools 14
        pbs_url = resolve_pbs_url(plat)
        pbs_archive = tmp_path / 'python-standalone.tar.gz'
        download(pbs_url, pbs_archive)
        extract_any(pbs_archive, frida_dir)

        py_root = frida_dir / 'python'
        py_exe = py_root / ('python.exe' if is_win else 'bin/python3')
        if not py_exe.exists():
            raise RuntimeError(f'Portable python executable not found at {py_exe}')

        subprocess.check_call([
            str(py_exe),
            '-m', 'pip', 'install',
            '--no-cache-dir',
            '--no-compile',
            f'frida=={args.frida_version}',
            f'frida-tools=={args.frida_tools_version}',
        ])

        # Copy precompiled official frida-java-bridge into frida/bridges/java-bridge.js
        bridges_dir = frida_dir / 'bridges'
        bridges_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(args.java_bridge).resolve(), bridges_dir / 'java-bridge.js')

        prune_python(py_root)

        # Smoke test portable Frida 17 runtime
        smoke = subprocess.check_output([
            str(py_exe),
            '-c',
            'import lzma, frida, frida_tools.repl, frida_tools.ps; print(frida.__version__)',
        ], text=True).strip()
        print(f'[verify frida] portable Python {platform.machine()} -> frida {smoke}')
        if smoke != args.frida_version:
            raise RuntimeError(f'Expected frida {args.frida_version}, got {smoke}')

        # Write metadata inside bundle
        meta = {
            'platform': plat,
            'mitmproxyVersion': args.mitmproxy_version,
            'fridaVersion': args.frida_version,
            'fridaToolsVersion': args.frida_tools_version,
            'hasJavaBridge': True,
        }
        (bundle_root / 'bundle-meta.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')

        # 3. Emit standalone mitmproxy, standalone frida, and two-in-one bundle archives
        pack_dir(mitm_dir, out_dir / f'drox-mitmproxy-{plat}.{ext}', is_zip=is_win)
        pack_dir(frida_dir, out_dir / f'drox-frida-{plat}.{ext}', is_zip=is_win)
        pack_dir(bundle_root, out_dir / f'drox-plugins-{plat}.{ext}', is_zip=is_win)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--platform', required=True, choices=list(PBS_TARGETS.keys()))
    parser.add_argument('--mitmproxy-version', required=True)
    parser.add_argument('--frida-version', required=True)
    parser.add_argument('--frida-tools-version', required=True)
    parser.add_argument('--java-bridge', required=True)
    parser.add_argument('--out-dir', required=True)
    build(parser.parse_args())
    return 0


if __name__ == '__main__':
    sys.exit(main())
