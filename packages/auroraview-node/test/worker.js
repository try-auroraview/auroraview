import { parentPort } from 'node:worker_threads';
import { createClient } from '../index.js';

await createClient({ content: { kind: 'html', value: '<p>Worker lifecycle</p>' }, visible: false });
parentPort.postMessage('ready');
