import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const source = join(root, 'packages/auroraview-node');
const npm = join(root, 'scripts/ci/node-package.mjs');
const temporaryRoot = realpathSync(tmpdir());
const staging = mkdtempSync(join(temporaryRoot, 'auroraview-package-'));

function run(args, cwd) {
  const result = spawnSync(process.execPath, args, { cwd, encoding: 'utf8', timeout: 60000 });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, result.stdout + result.stderr);
  return result.stdout;
}

try {
  const [{ filename }] = JSON.parse(run([npm, 'pack', '--json', '--pack-destination', staging], source));
  run([npm, 'install', '--prefix', staging, '--offline', '--ignore-scripts', '--no-audit', '--no-fund', join(staging, filename)], staging);
  // The installed package's test has no imports or paths back into the checkout.
  const fixture = readFileSync(join(root, 'examples/native_client/index.html'), 'utf8');
  const script = `
    import assert from 'node:assert/strict';
    import { once } from 'node:events';
    import { createClient } from '@auroraview/node';
    const client = await createClient({
      content: { kind: 'html', value: ${JSON.stringify(fixture)} }, visible: false,
      events: ['client.result'], bindings: { 'api.echo': value => value, 'api.fail': () => null }
    });
    try {
      const [value] = await once(client, 'client.result', {signal: AbortSignal.timeout(15000)});
      assert.equal(value.text, 'native round trip');
    } finally { await client.close(); }
  `;
  writeFileSync(join(staging, 'smoke.mjs'), script);
  run([join(staging, 'smoke.mjs')], staging);
  console.log('Installed native package passed without checkout dependencies');
} finally {
  // Only remove the direct temporary child created by this script.
  if (dirname(staging) !== temporaryRoot) throw new Error('Unexpected staging directory');
  rmSync(staging, { recursive: true, force: true });
}
