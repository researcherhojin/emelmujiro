import React, {
  createContext,
  useContext,
  useState,
  ReactNode,
  useCallback,
  useRef,
  useMemo,
} from 'react';
import { api } from '../services/api';
import { getEnvVar } from '../config/env';
import i18n from '../i18n';
import { BlogPost } from '../types';
import logger from '../utils/logger';

interface BlogContextType {
  posts: BlogPost[];
  currentPost: BlogPost | null;
  loading: boolean;
  error: string | null;
  /** True when the last fetchPostById got a 404 — lets BlogDetail render a
   *  noindex NotFound instead of a generic error (a blank 200 is a soft 404). */
  notFound: boolean;
  totalPages: number;
  currentPage: number;
  fetchPosts: (page?: number, category?: string) => Promise<void>;
  fetchPostById: (id: string | number) => Promise<void>;
  clearCurrentPost: () => void;
}

const BlogContext = createContext<BlogContextType | undefined>(undefined);

interface BlogProviderProps {
  children: ReactNode;
}

export const BlogProvider: React.FC<BlogProviderProps> = ({ children }) => {
  const [posts, setPosts] = useState<BlogPost[]>([]);
  const [currentPost, setCurrentPost] = useState<BlogPost | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [totalPages, setTotalPages] = useState(1);
  const [currentPage, setCurrentPage] = useState(1);

  const activeRequest = useRef<{ kind: 'list' | 'detail' } | null>(null);
  const fetchPosts = useCallback(async (page: number = 1, category?: string) => {
    const request = { kind: 'list' } as const;
    activeRequest.current = request;
    setLoading(true);
    setError(null);
    try {
      const configuredSize = Number(getEnvVar('POSTS_PER_PAGE'));
      const postsPerPage =
        Number.isInteger(configuredSize) && configuredSize > 0 ? Math.min(configuredSize, 100) : 6;
      const response = await api.getBlogPosts(page, postsPerPage, category);
      if (request !== activeRequest.current) return;

      if (response.data && response.data.results) {
        setPosts(response.data.results);
        setTotalPages(Math.ceil(response.data.count / postsPerPage));
        setCurrentPage(page);
      } else {
        setPosts([]);
        setTotalPages(1);
        setCurrentPage(1);
      }
    } catch (err) {
      if (request !== activeRequest.current) return;
      logger.warn('API call failed:', err instanceof Error ? err.message : 'Unknown error');
      setError(i18n.t('blogErrors.fetchPostsFailed'));
      setCurrentPage(1);
      setTotalPages(1);
      setPosts([]);
    } finally {
      if (request === activeRequest.current) setLoading(false);
    }
  }, []);

  const fetchPostById = useCallback(async (id: string | number) => {
    const request = { kind: 'detail' } as const;
    activeRequest.current = request;
    setLoading(true);
    setError(null);
    setNotFound(false);
    try {
      // Try API call first
      const response = await api.getBlogPost(id);
      if (request !== activeRequest.current) return;
      if (response.data) {
        setCurrentPost(response.data);
      } else {
        setError(i18n.t('blogErrors.fetchPostFailed'));
        setCurrentPost(null);
      }
    } catch (err) {
      if (request !== activeRequest.current) return;
      logger.warn('API call failed:', err instanceof Error ? err.message : 'Unknown error');
      setError(i18n.t('blogErrors.fetchPostFailed'));
      setNotFound((err as { response?: { status?: number } })?.response?.status === 404);
      setCurrentPost(null);
    } finally {
      if (request === activeRequest.current) setLoading(false);
    }
  }, []);

  const clearCurrentPost = useCallback(() => {
    if (activeRequest.current?.kind === 'detail') {
      activeRequest.current = null;
      setLoading(false);
      setError(null);
    }
    setNotFound(false);
    setCurrentPost(null);
  }, []);

  const value = useMemo<BlogContextType>(
    () => ({
      posts,
      currentPost,
      loading,
      error,
      notFound,
      totalPages,
      currentPage,
      fetchPosts,
      fetchPostById,
      clearCurrentPost,
    }),
    [
      posts,
      currentPost,
      loading,
      error,
      notFound,
      totalPages,
      currentPage,
      fetchPosts,
      fetchPostById,
      clearCurrentPost,
    ]
  );

  return <BlogContext.Provider value={value}>{children}</BlogContext.Provider>;
};

export const useBlog = () => {
  const context = useContext(BlogContext);
  if (!context) {
    throw new Error('useBlog must be used within a BlogProvider');
  }
  return context;
};
