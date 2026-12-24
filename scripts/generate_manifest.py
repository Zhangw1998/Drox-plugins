#!/usr/bin/env python3
"""Generate plugins-manifest.json with SHA-256 checksums for Drox."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def asset_entry(repo: str, tag: str, path: Path) -> dict:
    return {
        'file': path.name,
        'url': f'https://github.com/{repo}/releases/download/{tag}/{path.name}',
        'size': path.stat().st_size,
        'sha256': sha256_file(path),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', required=True)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--mitmproxy-version', required=True)
    parser.add_argument('--frida-version', required=True)
    parser.add_argument('--frida-tools-version', required=True)
    parser.add_argument('--assets-dir', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()

    assets_dir = Path(args.assets_dir)
    mitm_assets: dict[str, dict] = {}
    frida_assets: dict[str, dict] = {}
    bundle_assets: dict[str, dict] = {}
    server_assets: dict[str, dict] = {}

    for f in sorted(assets_dir.iterdir()):
        if not f.is_file() or f.name == 'plugins-manifest.json':
            continue
        m_mitm = re.fullmatch(r'drox-mitmproxy-([a-z0-9_-]+)\.(?:tar\.gz|zip)', f.name)
        if m_mitm:
            mitm_assets[m_mitm.group(1)] = asset_entry(args.repo, args.tag, f)
            continue
        m_frida = re.fullmatch(r'drox-frida-([a-z0-9_-]+)\.(?:tar\.gz|zip)', f.name)
        if m_frida:
            frida_assets[m_frida.group(1)] = asset_entry(args.repo, args.tag, f)
            continue
        m_bundle = re.fullmatch(r'drox-plugins-([a-z0-9_-]+)\.(?:tar\.gz|zip)', f.name)
        if m_bundle:
            bundle_assets[m_bundle.group(1)] = asset_entry(args.repo, args.tag, f)
            continue
        m_srv = re.fullmatch(r'frida-server-.+-android-([a-z0-9_]+)\.xz', f.name)
        if m_srv:
            server_assets[m_srv.group(1)] = asset_entry(args.repo, args.tag, f)

    manifest = {
        'schemaVersion': 1,
        'releaseTag': args.tag,
        'publishedAt': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'plugins': {
            'mitmproxy': {
                'version': args.mitmproxy_version,
                'policy': {
                    'minVersion': '12.0.0',
                    'maxExclusive': '13.0.0',
                    'recommendedVersion': args.mitmproxy_version,
                    'breakingHint': 'Drox 抓包引擎基于 mitmproxy 12.x 构建',
                },
                'assets': mitm_assets,
            },
            'frida': {
                'version': args.frida_version,
                'toolsVersion': args.frida_tools_version,
                'policy': {
                    'minVersion': '17.0.0',
                    'maxExclusive': '18.0.0',
                    'recommendedVersion': args.frida_version,
                    'breakingHint': 'Drox Hook 引擎基于 Frida 17 原生 API 与预编译 Java Bridge 构建',
                },
                'assets': frida_assets,
                'servers': server_assets,
            },
            'bundle': {
                'version': args.tag,
                'assets': bundle_assets,
            },
        },
    }

    out_path = Path(args.out)
    out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'[manifest] wrote {out_path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
