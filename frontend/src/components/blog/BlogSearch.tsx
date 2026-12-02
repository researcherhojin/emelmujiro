import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Search, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { BlogPost } from '../../types';
import { useBlog } from '../../contexts/BlogContext';
import { api, SEARCH_PAGE_SIZE } from '../../services/api';
import { localizePost } from '../../utils/localizePost';
import logger from '../../utils/logger';

export interface SearchPagination {
  page: number;
  total: number;
  goTo: (page: number) => void;
}

interface BlogSearchProps {
  onPaginationChange?: (pagination: SearchPagination | null) => void;
  onSearch?: (results: BlogPost[]) => void;
}

const BlogSearch: React.FC<BlogSearchProps> = ({ onSearch, onPaginationChange }) => {
  const { t, i18n } = useTranslation();
  const { posts } = useBlog();
  const [searchTerm, setSearchTerm] = useState('');
  const [resultCount, setResultCount] = useState<number | null>(null);
  const [pageError, setPageError] = useState(false);
  const [recentSearches, setRecentSearches] = useState<string[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const blurTimerRef = useRef<ReturnType<typeof setTimeout>>(null);

  const latestSearch = useRef<symbol | null>(null);

  useEffect(() => {
    return () => {
      latestSearch.current = null;
      if (blurTimerRef.current) {
        clearTimeout(blurTimerRef.current);
      }
    };
  }, []);

  // Load recent searches from localStorage
  useEffect(() => {
    try {
      const saved = localStorage.getItem('recentSearches');
      if (saved) {
        const searches = JSON.parse(saved);
        if (Array.isArray(searches)) {
          setRecentSearches(
            searches.filter((term) => typeof term === 'string' && term.trim()).slice(0, 5)
          );
        }
      }
    } catch (error) {
      logger.warn('Failed to parse recent searches, clearing corrupted data:', error);
      localStorage.removeItem('recentSearches');
      setRecentSearches([]);
    }
  }, []);

  // Save search to recent searches (caller guarantees non-empty trimmed term)
  const saveToRecentSearches = (term: string) => {
    const updated = [term, ...recentSearches.filter((s) => s !== term)].slice(0, 5);
    setRecentSearches(updated);
    localStorage.setItem('recentSearches', JSON.stringify(updated));
  };

  // Search function - try API first, fallback to local search
  const performSearch = useCallback(
    async (term: string, page = 1, newQuery = true) => {
      const request = Symbol();
      latestSearch.current = request;
      setPageError(false);
      if (newQuery) {
        setResultCount(null);
        onPaginationChange?.(term.trim() ? { page: 1, total: 1, goTo: () => {} } : null);
      }
      if (!term.trim()) {
        if (onSearch) onSearch(posts);
        return;
      }

      try {
        // Try API search first
        const response = await api.searchBlogPosts(term, i18n.language, page);
        if (request !== latestSearch.current) return;
        if (response.data && response.data.results) {
          const results = response.data.results;
          setResultCount(response.data.count);
          onPaginationChange?.({
            page,
            total: Math.ceil(response.data.count / SEARCH_PAGE_SIZE),
            goTo: (target) => performSearch(term, target, false),
          });
          if (onSearch) onSearch(results);
          return;
        }
      } catch (error) {
        if (request !== latestSearch.current) return;
        logger.warn('API search failed, using local search:', error);
      }

      if (!newQuery) {
        setPageError(true);
        return;
      }

      // Fallback to local search: the Korean fields, plus the view the
      // reader sees (English title, description and tags on /en for a
      // translated post; identical to the Korean post otherwise).
      const lowerTerm = term.toLowerCase();
      const matches = (post: BlogPost) =>
        post.title.toLowerCase().includes(lowerTerm) ||
        post.content.toLowerCase().includes(lowerTerm) ||
        (post.description && post.description.toLowerCase().includes(lowerTerm)) ||
        (post.category && post.category.toLowerCase().includes(lowerTerm)) ||
        (post.tags && post.tags.some((tag) => tag.toLowerCase().includes(lowerTerm)));
      const results = posts.filter(
        (post) => matches(post) || matches(localizePost(post, i18n.language))
      );

      setResultCount(results.length);
      if (onSearch) onSearch(results);
    },
    [posts, onSearch, onPaginationChange, i18n.language]
  );

  // Handle search input change
  const handleSearchChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const term = e.target.value;
    setSearchTerm(term);
    performSearch(term);
  };

  // Handle search submit
  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (searchTerm.trim()) {
      saveToRecentSearches(searchTerm);
      setShowSuggestions(false);
    }
  };

  // Clear search
  const clearSearch = () => {
    setSearchTerm('');
    performSearch('');
    inputRef.current?.focus();
  };

  // Apply recent search
  const applyRecentSearch = (term: string) => {
    setSearchTerm(term);
    performSearch(term);
    setShowSuggestions(false);
  };

  // Clear recent searches
  const clearRecentSearches = () => {
    setRecentSearches([]);
    localStorage.removeItem('recentSearches');
  };

  return (
    <div className="relative">
      <form onSubmit={handleSearchSubmit} className="relative">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
          <input
            ref={inputRef}
            type="text"
            value={searchTerm}
            onChange={handleSearchChange}
            onFocus={() => setShowSuggestions(true)}
            onBlur={() => {
              blurTimerRef.current = setTimeout(() => setShowSuggestions(false), 200);
            }}
            placeholder={t('blog.searchPlaceholder')}
            aria-label={t('blog.searchPlaceholder')}
            className="w-full pl-10 pr-10 py-3 border border-gray-200 dark:border-gray-700 rounded-full bg-gray-50 dark:bg-gray-900 text-gray-900 dark:text-white text-sm placeholder-gray-400 dark:placeholder-gray-500 focus:outline-hidden focus:border-gray-400 dark:focus:border-gray-500 focus:bg-white dark:focus:bg-gray-800 transition-all duration-300"
          />
          {searchTerm && (
            <button
              type="button"
              onClick={clearSearch}
              aria-label={t('blog.clearSearch')}
              className="absolute right-3 top-1/2 -translate-y-1/2"
            >
              <X className="w-5 h-5 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300" />
            </button>
          )}
        </div>
      </form>

      {/* Search suggestions */}
      {showSuggestions && recentSearches.length > 0 && (
        <div className="absolute top-full mt-2 w-full bg-white dark:bg-gray-900 border border-gray-100 dark:border-gray-800 rounded-2xl shadow-lg shadow-gray-200/50 dark:shadow-gray-900/50 z-10">
          <div className="p-2">
            <div className="flex justify-between items-center mb-2">
              <span className="text-sm text-gray-500 dark:text-gray-400">
                {t('blog.recentSearches')}
              </span>
              <button
                onClick={clearRecentSearches}
                className="text-xs text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300"
              >
                {t('blog.clearAll')}
              </button>
            </div>
            {recentSearches.map((term) => (
              <button
                key={term}
                onClick={() => applyRecentSearch(term)}
                className="block w-full text-left px-2 py-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded text-gray-900 dark:text-gray-200"
              >
                {term}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Search results info */}
      {pageError && <p role="alert">{t('blogErrors.fetchPostsFailed')}</p>}
      {searchTerm && resultCount !== null && (
        <div className="mt-2 text-sm text-gray-600 dark:text-gray-400">
          {resultCount > 0 ? (
            <span>{t('blog.searchResults', { count: resultCount })}</span>
          ) : (
            <span>{t('blog.noSearchResults')}</span>
          )}
        </div>
      )}
    </div>
  );
};

export default BlogSearch;
