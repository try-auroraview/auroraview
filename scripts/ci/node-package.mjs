// Run the npm shipped with the selected Node runtime, not an unrelated system npm.
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';

const bin = dirname(process.execPath);
const npm = [
  resolve(bin, 'node_modules/npm/bin/npm-cli.js'),
  resolve(bin, '../lib/node_modules/npm/bin/npm-cli.js'),
].find(existsSync);
if (!npm) throw new Error('The selected Node distribution has no bundled npm');
const result = spawnSync(process.execPath, [npm, ...process.argv.slice(2)], { stdio: 'inherit' });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
