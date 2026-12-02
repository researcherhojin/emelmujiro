import { isValidElement, StrictMode } from 'react';
import ReactDOM from 'react-dom/client';
import env from '../config/env';
import logger from '../utils/logger';
import { initAnalytics } from '../utils/analytics';
import { checkPerformanceBudget, initPerformanceMonitoring } from '../utils/webVitals';
import { registerChunkReload } from '../utils/chunkReload';

const render = vi.hoisted(() => vi.fn());
vi.mock('react-dom/client', () => ({ default: { createRoot: vi.fn(() => ({ render })) } }));
vi.mock('../App', () => ({ default: () => null }));
vi.mock('../config/env', () => ({ default: { IS_DEVELOPMENT: false, IS_PRODUCTION: true } }));
vi.mock('../utils/logger', () => ({ default: { warn: vi.fn() } }));
vi.mock('../utils/analytics', () => ({ initAnalytics: vi.fn() }));
vi.mock('../utils/chunkReload', () => ({ registerChunkReload: vi.fn() }));
vi.mock('../utils/webVitals', () => ({
  initPerformanceMonitoring: vi.fn(),
  checkPerformanceBudget: vi.fn(),
}));

beforeEach(() => {
  vi.resetModules();
  env.IS_DEVELOPMENT = false;
  env.IS_PRODUCTION = true;
  document.body.innerHTML = '<div id="root"></div>';
});

it('mounts the application and removes legacy service workers and caches', async () => {
  const unregister = vi.fn().mockResolvedValue(true);
  const removeCache = vi.fn().mockResolvedValue(true);
  vi.stubGlobal('navigator', { serviceWorker: { getRegistrations: async () => [{ unregister }] } });
  vi.stubGlobal('caches', { keys: async () => ['legacy-cache'], delete: removeCache });
  await import('../main');
  expect(initAnalytics).toHaveBeenCalledOnce();
  expect(registerChunkReload).toHaveBeenCalledBefore(render);
  expect(ReactDOM.createRoot).toHaveBeenCalledWith(document.getElementById('root'));
  const element = render.mock.calls[0][0];
  expect(isValidElement(element) && element.type === StrictMode).toBe(true);
  expect(unregister).toHaveBeenCalledOnce();
  expect(removeCache).toHaveBeenCalledWith('legacy-cache');
  expect(initPerformanceMonitoring).toHaveBeenCalledWith({ enableLogging: false, sampleRate: 0.1 });
  expect(checkPerformanceBudget).not.toHaveBeenCalled();
});

it('runs development budget checks without browser cleanup APIs', async () => {
  env.IS_DEVELOPMENT = true;
  env.IS_PRODUCTION = false;
  vi.stubGlobal('navigator', {});
  await import('../main');
  expect(initPerformanceMonitoring).toHaveBeenCalledWith({ enableLogging: true, sampleRate: 1 });
  expect(checkPerformanceBudget).toHaveBeenCalledOnce();
});

it('continues startup when access to the service worker API is blocked', async () => {
  vi.stubGlobal('navigator', {
    get serviceWorker() {
      throw new Error('Access denied');
    },
  });
  await import('../main');
  expect(initPerformanceMonitoring).toHaveBeenCalledOnce();
});

it('unregisters old workers when Cache Storage is unavailable', async () => {
  const unregister = vi.fn();
  vi.stubGlobal('navigator', { serviceWorker: { getRegistrations: async () => [{ unregister }] } });
  await import('../main');
  expect(unregister).toHaveBeenCalledOnce();
});

it('reports cleanup failures while keeping the application mounted', async () => {
  const error = new Error('Storage unavailable');
  vi.stubGlobal('navigator', {
    serviceWorker: { getRegistrations: vi.fn().mockRejectedValue(error) },
  });
  vi.stubGlobal('caches', { keys: vi.fn().mockRejectedValue(error) });
  await import('../main');
  expect(logger.warn).toHaveBeenCalledWith('Service worker cleanup failed:', error);
  expect(logger.warn).toHaveBeenCalledWith('Cache cleanup failed:', error);
  expect(render).toHaveBeenCalledOnce();
});

it('reports a missing mount point before trying to render', async () => {
  document.getElementById('root')!.remove();
  await expect(import('../main')).rejects.toThrow('Failed to find the root element');
  expect(ReactDOM.createRoot).not.toHaveBeenCalled();
});
