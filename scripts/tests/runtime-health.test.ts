import { test } from 'node:test';
import assert from 'node:assert/strict';
import { verifyRuntime } from '../maintenance/health.ts';
import type { Command } from '../shared/runtime.ts';

const sha = 'a'.repeat(40);
const bindings: Record<string, string> = {
  'backend 8000': '127.0.0.1:18001',
  'umami 3000': '127.0.0.1:13001',
  'frontend 80': '127.0.0.1:18081',
};

function readyCommand(proxy = '405', commit = sha): Command {
  return (binary, args) => {
    if (binary === 'docker' && args.includes('port')) {
      assert.ok(args.includes('compose'));
      return bindings[args.slice(-2).join(' ')] ?? '';
    }
    if (binary === 'docker') return '';
    assert.equal(binary, 'curl');
    switch (args.at(-1)) {
      case 'http://127.0.0.1:18001/api/health/':
        return JSON.stringify({ status: 'healthy', commit });
      case 'http://127.0.0.1:13001/api/heartbeat':
      case 'http://127.0.0.1:18081/':
        return '';
      case 'http://127.0.0.1:18081/umami/api/send':
        return proxy;
      default:
        throw new Error('Unexpected readiness URL');
    }
  };
}

test('readiness retries asynchronous nginx reload on the published ports without repeating the reload', () => {
  let proxy = 0,
    reload = 0,
    waits = 0;
  const ready = readyCommand();
  verifyRuntime({
    sha,
    reload: true,
    wait: () => waits++,
    run: (binary, args) => {
      if (binary === 'docker' && args.includes('reload')) reload++;
      const output = ready(binary, args);
      if (args.includes('%{http_code}') && ++proxy < 3) return '502';
      return output;
    },
  });
  assert.equal(reload, 1);
  assert.equal(waits, 2);
  assert.equal(proxy, 3);
});

test('readiness rejects unknown or stale commits and unexpected proxy responses', () => {
  for (const commit of ['unknown', 'b'.repeat(40)]) {
    assert.throws(
      () => verifyRuntime({ sha, attempts: 1, run: readyCommand('405', commit) }),
      /Backend commit mismatch/
    );
  }
  for (const code of ['200', '403', '404', '429', '502']) {
    assert.throws(
      () => verifyRuntime({ sha, attempts: 1, run: readyCommand(code) }),
      new RegExp(`Analytics proxy returned ${code}, expected 405`)
    );
  }
});

test('readiness rejects missing or non-loopback bindings before sending probes', () => {
  for (const address of ['', '0.0.0.0:8080']) {
    const ready = readyCommand();
    const run: Command = (binary, args) => {
      assert.equal(binary, 'docker');
      return args.includes('frontend') ? address : ready(binary, args);
    };
    assert.throws(
      () => verifyRuntime({ sha, attempts: 1, run }),
      /Missing loopback binding for frontend port 80/
    );
  }
});
