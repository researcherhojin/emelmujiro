import { REPO_ROOT } from '../shared/paths.ts';
import type { Command } from '../shared/runtime.ts';

export function verifyRuntime({
  run,
  sha,
  compose = ['compose', '--project-directory', REPO_ROOT],
  reload = false,
  attempts = 12,
  wait = () => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 5000),
}: {
  run: Command;
  sha: string;
  compose?: string[];
  reload?: boolean;
  attempts?: number;
  wait?: () => unknown;
}): void {
  if (!/^[a-f0-9]{40}$/.test(sha)) throw new Error('Invalid expected commit');
  if (reload) {
    run('docker', ['exec', 'emelmujiro-frontend', 'nginx', '-t']);
    run('docker', ['exec', 'emelmujiro-frontend', 'nginx', '-s', 'reload']);
  }
  const origin = (service: string, port: string) => {
    const address = run('docker', [...compose, 'port', service, port]).trim();
    if (!/^127\.0\.0\.1:\d+$/.test(address)) {
      throw new Error(`Missing loopback binding for ${service} port ${port}`);
    }
    return `http://${address}`;
  };
  for (let attempt = 0; attempt < attempts; attempt++) {
    try {
      const backendOrigin = origin('backend', '8000');
      const analyticsOrigin = origin('umami', '3000');
      const frontendOrigin = origin('frontend', '80');
      const backend = JSON.parse(
        run('curl', ['-fsS', '--max-time', '10', `${backendOrigin}/api/health/`])
      );
      if (backend.status !== 'healthy' || backend.commit !== sha)
        throw new Error('Backend commit mismatch');
      run('curl', ['-fsS', '--max-time', '10', `${analyticsOrigin}/api/heartbeat`]);
      run('docker', ['exec', 'emelmujiro-umami-db', 'pg_isready', '-U', 'umami', '-d', 'umami']);
      run('curl', ['-fsS', '--max-time', '10', `${frontendOrigin}/`]);
      const code = run('curl', [
        '-sS',
        '--max-time',
        '10',
        '-o',
        '/dev/null',
        '-w',
        '%{http_code}',
        `${frontendOrigin}/umami/api/send`,
      ]).trim();
      if (code !== '405') throw new Error(`Analytics proxy returned ${code}, expected 405`);
      return;
    } catch (error) {
      if (attempt === attempts - 1) throw error;
      wait();
    }
  }
  throw new Error('No readiness attempts configured');
}
