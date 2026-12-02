import * as constants from '../constants';

describe('constants', () => {
  describe('Site URL', () => {
    it('should have SITE_URL defined as a valid HTTPS URL', () => {
      expect(constants.SITE_URL).toBeDefined();
      expect(typeof constants.SITE_URL).toBe('string');
      expect(constants.SITE_URL).toMatch(/^https:\/\//);
    });

    it('should not have a trailing slash', () => {
      expect(constants.SITE_URL.endsWith('/')).toBe(false);
    });
  });
  describe('Contact Information', () => {
    it('should have CONTACT_EMAIL defined', () => {
      expect(constants.CONTACT_EMAIL).toBeDefined();
      expect(typeof constants.CONTACT_EMAIL).toBe('string');
      expect(constants.CONTACT_EMAIL).toContain('@');
    });

    it('should have phone, representative name, and business number defined', () => {
      expect(constants.CONTACT_PHONE).toBeTruthy();
      expect(constants.CONTACT_PHONE_INTL).toBeTruthy();
      expect(constants.REPRESENTATIVE_NAME_KO).toBeTruthy();
      expect(constants.REPRESENTATIVE_NAME_EN).toBeTruthy();
      expect(constants.BUSINESS_NUMBER).toBeTruthy();
    });
  });
});

it.each([
  ['CONTACT_EMAIL', 'contact@emelmujiro.com'],
  ['CONTACT_PHONE', '010-0000-0000'],
  ['CONTACT_PHONE_INTL', '+82 10-0000-0000'],
  ['REPRESENTATIVE_NAME_KO', '에멜무지로 대표'],
  ['REPRESENTATIVE_NAME_EN', 'Emelmujiro CEO'],
  ['BUSINESS_NUMBER', '000-00-00000'],
] as const)('uses the configured %s and falls back for an empty value', async (name, fallback) => {
  vi.stubEnv(`VITE_${name}`, 'configured');
  vi.resetModules();
  expect((await import('../constants'))[name]).toBe('configured');
  vi.stubEnv(`VITE_${name}`, '');
  vi.resetModules();
  expect((await import('../constants'))[name]).toBe(fallback);
});
