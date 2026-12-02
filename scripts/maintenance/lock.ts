import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { setTimeout as delay } from 'node:timers/promises';
import { ensurePrivateDir } from '../shared/private-fs.ts';

// Do not steal locks by age or PID: an orphaned child may still be mutating Docker.
// After an unclean exit, an operator must inspect processes before removing the lock.
export function acquireLock(file: string, operation: string): () => void {
  ensurePrivateDir(path.dirname(file));
  const owner = JSON.stringify({ pid: process.pid, token: crypto.randomUUID(), operation });
  fs.writeFileSync(file, owner, { flag: 'wx', mode: 0o600 });
  return () => {
    if (fs.readFileSync(file, 'utf8') !== owner) throw new Error('Maintenance lock owner changed');
    fs.unlinkSync(file);
  };
}

export async function acquireSecurityLock(
  file: string,
  retries = 60,
  wait = () => delay(30_000)
): Promise<() => void> {
  for (let attempt = 0; ; attempt++) {
    try {
      return acquireLock(file, 'security');
    } catch (error) {
      const failure = error as NodeJS.ErrnoException;
      if (failure.code !== 'EEXIST' || failure.path !== file) throw error;
      if (attempt === retries) {
        throw new Error(
          `[${new Date().toISOString()}] Security check exhausted maintenance lock retries`
        );
      }
      if (attempt === 0) {
        console.error(`[${new Date().toISOString()}] Security check waiting for maintenance lock`);
      }
    }
    await wait();
  }
}
