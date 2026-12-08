import { createServer } from 'node:http';
import { fileURLToPath } from 'node:url';
import handler from 'serve-handler';

// Own the HTTP server in the test runner so teardown closes it normally on
// every platform, including managed Windows environments without taskkill.
export default async function setup(config) {
  const root = fileURLToPath(new URL('./test-app/', import.meta.url));
  const url = new URL(config.projects[0].use.baseURL);
  const server = createServer((request, response) => {
    handler(request, response, { public: root, symlinks: true }).catch(error => {
      response.destroy(error);
    });
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(Number(url.port), url.hostname, () => {
      server.off('error', reject);
      resolve();
    });
  });
  return async () => {
    await new Promise((resolve, reject) => {
      server.close(error => error ? reject(error) : resolve());
      server.closeAllConnections();
    });
  };
}
