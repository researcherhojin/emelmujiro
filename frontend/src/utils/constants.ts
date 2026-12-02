/**
 * Application-wide constants
 */

// Site URL (canonical base for SEO, OG tags, structured data)
export const SITE_URL = 'https://emelmujiro.com';

// Contact & business identity (override in gitignored frontend/.env.local or frontend/.env.production.local)
export const CONTACT_EMAIL = import.meta.env.VITE_CONTACT_EMAIL || 'contact@emelmujiro.com';
export const CONTACT_PHONE = import.meta.env.VITE_CONTACT_PHONE || '010-0000-0000';
export const CONTACT_PHONE_INTL = import.meta.env.VITE_CONTACT_PHONE_INTL || '+82 10-0000-0000';
export const REPRESENTATIVE_NAME_KO =
  import.meta.env.VITE_REPRESENTATIVE_NAME_KO || '에멜무지로 대표';
export const REPRESENTATIVE_NAME_EN =
  import.meta.env.VITE_REPRESENTATIVE_NAME_EN || 'Emelmujiro CEO';
export const BUSINESS_NUMBER = import.meta.env.VITE_BUSINESS_NUMBER || '000-00-00000';
