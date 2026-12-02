import { useRef, useEffect, useCallback } from 'react';
import { useNavigate, useLocation } from 'react-router';
import { useLocalizedPath, stripLangPrefix } from './useLocalizedPath';

/**
 * Hook for scrolling to a section by ID, with cross-page navigation support.
 * Navigates to "/" first if not already there, then scrolls after a short delay.
 */
export const useScrollToSection = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { localizedPath } = useLocalizedPath();
  const scrollTimerRef = useRef<ReturnType<typeof setTimeout>>(null);

  useEffect(() => {
    return () => {
      if (scrollTimerRef.current) clearTimeout(scrollTimerRef.current);
    };
  }, []);

  const scrollToSection = useCallback(
    (sectionId: string) => {
      if (stripLangPrefix(location.pathname) !== '/') {
        navigate(localizedPath('/'));
        scrollTimerRef.current = setTimeout(() => {
          const element = document.getElementById(sectionId);
          if (element) {
            element.scrollIntoView({ behavior: 'smooth' });
          }
        }, 100);
      } else {
        const element = document.getElementById(sectionId);
        if (element) {
          element.scrollIntoView({ behavior: 'smooth' });
        }
      }
    },
    [navigate, localizedPath, location.pathname]
  );

  return scrollToSection;
};
