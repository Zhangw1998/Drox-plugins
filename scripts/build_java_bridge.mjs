#!/usr/bin/env node
/**
 * Bundle official `frida-java-bridge` into a single Frida 17 GumJS-compatible file
 * exposing `globalThis.Java` so Drox scripts run natively on Frida 17 without Node.js on user machines.
 */
import { execSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const outFile = path.resolve(process.argv[2] || 'dist/java-bridge.js');
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'drox-java-bridge-'));

try {
  fs.writeFileSync(
    path.join(tmpDir, 'package.json'),
    JSON.stringify({ name: 'drox-java-bridge-builder', private: true }, null, 2),
  );
  execSync('npm install --no-audit --no-fund frida-java-bridge@latest buffer@latest esbuild@latest', {
    cwd: tmpDir,
    stdio: 'inherit',
  });

  const entryPath = path.join(tmpDir, 'entry.mjs');
  fs.writeFileSync(
    entryPath,
    [
      "import Java from 'frida-java-bridge';",
      "if (typeof globalThis.Java === 'undefined') {",
      '  globalThis.Java = Java;',
      '}',
      '',
    ].join('\n'),
  );

  fs.mkdirSync(path.dirname(outFile), { recursive: true });
  execSync(
    `npx esbuild "${entryPath}" --bundle --format=iife --platform=neutral --main-fields=module,main --target=es2020 --minify --outfile="${outFile}"`,
    { cwd: tmpDir, stdio: 'inherit' },
  );

  const stat = fs.statSync(outFile);
  if (stat.size < 10_000) {
    throw new Error(`Unexpectedly small java-bridge bundle: ${stat.size} bytes`);
  }
  console.log(`Built ${outFile} (${stat.size} bytes)`);
} finally {
  fs.rmSync(tmpDir, { recursive: true, force: true });
}
