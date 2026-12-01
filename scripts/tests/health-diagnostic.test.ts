import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { test, type TestContext } from 'node:test';

const script = path.join(import.meta.dirname, '../deploy/health-check.sh');

function diagnose(t: TestContext, scenario: string, quiet = true) {
  const directory = mkdtempSync(path.join(tmpdir(), 'compose-health-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const fixture = path.join(directory, 'commands.sh');
  const requests = path.join(directory, 'requests');
  writeFileSync(requests, '');
  writeFileSync(
    fixture,
    `docker() {
  case "$1 $2" in
    "compose ps")
      local svc=\${!#}
      test "$4" = '{{.ID}} {{.State}} {{.Health}}' || return 1
      case "$SCENARIO:$svc" in
        states:backend) echo "$svc-id running starting" ;;
        states:frontend) echo "$svc-id running unhealthy" ;;
        states:umami) echo "$svc-id running" ;;
        states:umami-db|stopped:*) return 0 ;;
        probe-errors:backend) return 1 ;;
        *) echo "$svc-id running healthy" ;;
      esac ;;
    "compose port")
      case "$3 $4" in
        'backend 8000') echo '127.0.0.1:18001' ;;
        'frontend 80') test "$SCENARIO" != 'missing-port' && echo '127.0.0.1:18081' ;;
        *) return 1 ;;
      esac ;;
    "compose logs")
      echo "Can't retrieve logs" >&2 ;;
    "logs --since")
      test "$3" = 1h || return 1
      case "$4" in backend-id|umami-id) ;; *) return 1 ;; esac
      case "$SCENARIO:$4" in
        healthy:*) return 0 ;;
        no-driver:backend-id) echo 'configured logging driver does not support reading' >&2; return 1 ;;
        unreadable:backend-id) echo 'ERROR private-partial-line'; echo 'private-diagnostic' >&2; return 1 ;;
        warnings:backend-id)
          for ((i=0; i<10; i++)); do echo 'ERROR private-log-entry' >&2; done
          echo 'Traceback private-log-entry' ;;
        warnings:umami-id)
          for ((i=0; i<6; i++)); do echo 'EXCEPTION private-log-entry' >&2; done ;;
        *) echo 'INFO healthy' ;;
      esac ;;
    "stats --no-stream")
      shift 4
      case "$SCENARIO:$*" in
        states:'backend-id frontend-id umami-id'|probe-errors:'frontend-id umami-id umami-db-id') ;;
        stopped:*) echo 'unexpected stats call' >> "$REQUESTS"; return 1 ;;
        *:'backend-id frontend-id umami-id umami-db-id') ;;
        *) return 1 ;;
      esac
      for id in "$@"; do
        case "$SCENARIO:$id" in
          thresholds:backend-id) echo 'backend 50.00% 1024MiB / 2GiB' ;;
          thresholds:frontend-id) echo 'frontend 50.01% 20KiB / 2GiB' ;;
          thresholds:umami-id) echo 'umami 1.00% 1.001GiB / 2GiB' ;;
          missing-stats:backend-id) continue ;;
          malformed-stats:backend-id) echo 'backend -- -- / --' ;;
          *) echo "\${id%-id} 0.20% 32MiB / 2GiB" ;;
        esac
      done
      test "$SCENARIO" != probe-errors ;;
    "system df")
      printf 'Local Volumes\\t10MB\\n'
      test "$SCENARIO" = incomplete-disk || printf 'Build Cache\\t2MB\\n'
      test "$SCENARIO" != probe-errors ;;
    *) return 1 ;;
  esac
}
df() {
  local usage=40%
  case "$SCENARIO" in
    thresholds) usage=90% ;;
    disk-full) usage=91% ;;
    incomplete-disk) usage=unknown ;;
  esac
  printf 'Filesystem Size Used Avail Use%% Mounted\\nfixture 10G 4G 6G %s /\\n' "$usage"
  test "$SCENARIO" != probe-errors
}
curl() {
  printf '%s\\n' "$*" >> "$REQUESTS"
  case "\${!#}" in
    http://127.0.0.1:18001/api/health/|http://127.0.0.1:18081/) printf 200 ;;
    http://127.0.0.1:18081/umami/api/send)
      if test "$SCENARIO" = missing-route; then printf 404; else printf 405; fi ;;
    *) return 7 ;;
  esac
}
`
  );
  const result = spawnSync('bash', [script, ...(quiet ? ['--quiet'] : [])], {
    encoding: 'utf8',
    env: { ...process.env, BASH_ENV: fixture, SCENARIO: scenario, REQUESTS: requests },
  });
  assert.ifError(result.error);
  return {
    status: result.status,
    output: result.stdout + result.stderr,
    calls: readFileSync(requests, 'utf8'),
  };
}

test('quiet healthy diagnostic sends only GETs to published Compose endpoints', (t) => {
  const { status, output, calls } = diagnose(t, 'healthy');
  assert.equal(status, 0, output);
  assert.equal(output, '');
  assert.deepEqual(
    calls
      .trim()
      .split('\n')
      .map((command) => command.split(' ').at(-1)),
    [
      'http://127.0.0.1:18001/api/health/',
      'http://127.0.0.1:18081/',
      'http://127.0.0.1:18081/umami/api/send',
    ]
  );
  assert.doesNotMatch(calls, /POST| --?data\b| -d\b/);
  const full = diagnose(t, 'healthy', false);
  assert.equal(full.status, 0, full.output);
  assert.match(full.output, /backend: 0 matching log lines/);
});

test('failed log read produces a quiet-mode failure without exposing partial records', (t) => {
  const { status, output } = diagnose(t, 'unreadable');
  assert.equal(status, 1);
  assert.match(output, /backend: could not read container logs/);
  assert.match(output, /1 failure\(s\), 0 warning\(s\)/);
  assert.doesNotMatch(output, /matching log lines|private-/);
});

test('disabled log driver fails even when Compose reports success', (t) => {
  const { status, output } = diagnose(t, 'no-driver', false);
  assert.equal(status, 1, output);
  assert.match(output, /backend: could not read container logs/);
  assert.match(output, /umami: 0 matching log lines/);
  assert.doesNotMatch(output, /backend: 0 matching log lines|configured logging driver/);
});

test('stdout and stderr findings retain warning thresholds and conceal log records', (t) => {
  const { status, output } = diagnose(t, 'warnings');
  assert.equal(status, 0, output);
  assert.match(output, /backend: 11 matching log lines/);
  assert.match(output, /umami: 6 matching log lines/);
  assert.match(output, /2 warning\(s\), 0 failures/);
  assert.doesNotMatch(output, /private-/);
});

test('starting, unhealthy, unmonitored and stopped services fail readiness', (t) => {
  const { status, output } = diagnose(t, 'states');
  assert.equal(status, 1, output);
  for (const message of [
    'backend: running (starting)',
    'frontend: running (unhealthy)',
    'umami: running (no health status)',
    'umami-db: no running container',
    '4 failure(s), 0 warning(s)',
  ]) {
    assert.ok(output.includes(message), output);
  }
  const stopped = diagnose(t, 'stopped');
  assert.equal(stopped.status, 1, stopped.output);
  assert.doesNotMatch(stopped.calls, /stats/);
});

test('resource and disk warnings retain strict thresholds and IEC units', (t) => {
  const { status, output } = diagnose(t, 'thresholds');
  assert.equal(status, 0, output);
  assert.match(output, /frontend: CPU 50\.01%/);
  assert.match(output, /umami: memory 1\.001GiB/);
  assert.match(output, /Disk 90% used/);
  assert.match(output, /3 warning\(s\), 0 failures/);
  assert.doesNotMatch(output, /backend:/);
  const full = diagnose(t, 'disk-full');
  assert.equal(full.status, 1, full.output);
  assert.match(full.output, /Disk 91% used/);
});

test('unreadable status, resource and disk probes report failures after partial output', (t) => {
  const { status, output } = diagnose(t, 'probe-errors');
  assert.equal(status, 1, output);
  assert.match(output, /backend: could not read Compose status/);
  assert.match(output, /could not read resource usage/);
  assert.match(output, /could not read filesystem usage/);
  assert.match(output, /could not read volume and build cache usage/);
  assert.match(output, /4 failure\(s\), 0 warning\(s\)/);
});

test('missing or malformed samples fail even when the probe exits successfully', (t) => {
  for (const scenario of ['missing-stats', 'malformed-stats', 'incomplete-disk']) {
    const { status, output } = diagnose(t, scenario);
    assert.equal(status, 1, output);
    if (scenario === 'incomplete-disk') {
      assert.match(output, /could not read filesystem usage/);
      assert.match(output, /could not read volume and build cache usage/);
    } else {
      assert.match(output, /could not read resource usage/);
    }
  }
});

test('unresolved frontend port fails without probing a default or unrelated port', (t) => {
  const { status, output, calls } = diagnose(t, 'missing-port');
  assert.equal(status, 1);
  assert.match(output, /Frontend: cannot resolve loopback binding for port 80/);
  assert.doesNotMatch(calls, /18081|8080|umami/);
});

test('missing analytics route fails the read-only proxy check', (t) => {
  const { status, output } = diagnose(t, 'missing-route');
  assert.equal(status, 1);
  assert.match(output, /Umami \/umami\/api\/send: 404/);
});
