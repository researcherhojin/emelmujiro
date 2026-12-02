import { renderHook, act } from '@testing-library/react';
import { MemoryRouter, Routes, Route, Outlet } from 'react-router';
import React from 'react';
import { stripLangPrefix, useLocalizedPath } from '../useLocalizedPath';

// --- Pure utility function tests ---

describe('stripLangPrefix', () => {
  it('strips /en prefix from paths', () => {
    expect(stripLangPrefix('/en/profile')).toBe('/profile');
    expect(stripLangPrefix('/en/insights/123')).toBe('/insights/123');
  });

  it('returns "/" for /en root', () => {
    expect(stripLangPrefix('/en')).toBe('/');
    expect(stripLangPrefix('/en/')).toBe('/');
  });

  it('does not strip from Korean paths (no prefix)', () => {
    expect(stripLangPrefix('/')).toBe('/');
    expect(stripLangPrefix('/profile')).toBe('/profile');
    expect(stripLangPrefix('/insights/123')).toBe('/insights/123');
  });

  it('does not strip "en" when not a prefix segment', () => {
    expect(stripLangPrefix('/enable')).toBe('/enable');
    expect(stripLangPrefix('/content')).toBe('/content');
    expect(stripLangPrefix('/enx')).toBe('/enx');
  });

  it('strips only the leading segment and keeps a trailing slash', () => {
    expect(stripLangPrefix('/en/insights/')).toBe('/insights/');
    expect(stripLangPrefix('/en/en')).toBe('/en');
  });

  it('returns "/" for an empty pathname', () => {
    expect(stripLangPrefix('')).toBe('/');
  });
});

// --- Hook tests ---

const mockNavigate = vi.fn();

vi.mock('react-router', async () => {
  const actual = await vi.importActual('react-router');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

/**
 * Creates a wrapper matching the real App.tsx route structure:
 *   / → children (Korean default, no lang param)
 *   /en → children (English, literal path — no :lang param)
 */
function createWrapper(initialEntries: string[]) {
  const outlet = React.createElement(Outlet);
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return React.createElement(
      MemoryRouter,
      { initialEntries },
      React.createElement(
        Routes,
        null,
        // Korean routes: / with explicit child paths
        React.createElement(
          Route,
          { path: '/', element: outlet },
          React.createElement(Route, { index: true, element: children }),
          React.createElement(Route, { path: 'contact', element: children }),
          React.createElement(Route, { path: 'insights', element: children }),
          React.createElement(Route, { path: 'insights/:slug', element: children }),
          React.createElement(Route, { path: 'profile', element: children })
        ),
        // English routes: /en with explicit child paths (literal, not :lang)
        React.createElement(
          Route,
          { path: '/en', element: outlet },
          React.createElement(Route, { index: true, element: children }),
          React.createElement(Route, { path: 'contact', element: children }),
          React.createElement(Route, { path: 'insights', element: children }),
          React.createElement(Route, { path: 'insights/:slug', element: children }),
          React.createElement(Route, { path: 'profile', element: children })
        )
      )
    );
  };
}

describe('useLocalizedPath hook', () => {
  beforeEach(() => {
    mockNavigate.mockClear();
  });

  it('returns Korean as default language on root', () => {
    const { result } = renderHook(() => useLocalizedPath(), {
      wrapper: createWrapper(['/']),
    });
    expect(result.current.currentLang).toBe('ko');
    expect(result.current.langPrefix).toBe('');
  });

  it('returns Korean for unprefixed paths', () => {
    const { result } = renderHook(() => useLocalizedPath(), {
      wrapper: createWrapper(['/profile']),
    });
    expect(result.current.currentLang).toBe('ko');
    expect(result.current.langPrefix).toBe('');
  });

  it('detects English from URL params', () => {
    const { result } = renderHook(() => useLocalizedPath(), {
      wrapper: createWrapper(['/en/profile']),
    });
    expect(result.current.currentLang).toBe('en');
    expect(result.current.langPrefix).toBe('/en');
  });

  describe('localizedPath', () => {
    it('returns path as-is for Korean', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/profile']),
      });
      expect(result.current.localizedPath('/contact')).toBe('/contact');
    });

    it('prefixes path with /en for English', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/en/profile']),
      });
      expect(result.current.localizedPath('/contact')).toBe('/en/contact');
    });

    it('does not prefix external URLs', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/en/profile']),
      });
      expect(result.current.localizedPath('https://example.com')).toBe('https://example.com');
      expect(result.current.localizedPath('http://example.com')).toBe('http://example.com');
    });

    it('does not prefix hash-only paths', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/en/profile']),
      });
      expect(result.current.localizedPath('#section')).toBe('#section');
    });

    it('does not double-prefix paths already containing /en', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/en/profile']),
      });
      expect(result.current.localizedPath('/en/contact')).toBe('/en/contact');
      expect(result.current.localizedPath('/en')).toBe('/en');
    });
  });

  describe('localizedNavigate', () => {
    it('navigates to localized path for English', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/en/profile']),
      });
      act(() => {
        result.current.localizedNavigate('/contact');
      });
      expect(mockNavigate).toHaveBeenCalledWith('/en/contact');
    });

    it('navigates without prefix for Korean', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/profile']),
      });
      act(() => {
        result.current.localizedNavigate('/contact');
      });
      expect(mockNavigate).toHaveBeenCalledWith('/contact');
    });

    it('passes NavigateOptions when provided', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/profile']),
      });
      act(() => {
        result.current.localizedNavigate('/contact', { replace: true });
      });
      expect(mockNavigate).toHaveBeenCalledWith('/contact', { replace: true });
    });
  });

  describe('switchLanguagePath', () => {
    it('keeps the selected service and fragment when switching language', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/contact?service=llm-genai#details']),
      });
      expect(result.current.switchLanguagePath('en')).toBe('/en/contact?service=llm-genai#details');
    });

    it('switches from Korean to English', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/profile']),
      });
      expect(result.current.switchLanguagePath('en')).toBe('/en/profile');
    });

    it('switches from English to Korean', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/en/profile']),
      });
      expect(result.current.switchLanguagePath('ko')).toBe('/profile');
    });

    it('switches language on root path', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/']),
      });
      expect(result.current.switchLanguagePath('en')).toBe('/en');
    });

    it('switches language on nested path', () => {
      const { result } = renderHook(() => useLocalizedPath(), {
        wrapper: createWrapper(['/en/insights/123']),
      });
      expect(result.current.switchLanguagePath('ko')).toBe('/insights/123');
    });
  });
});
