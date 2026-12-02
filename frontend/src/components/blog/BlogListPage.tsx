import React, { memo, useEffect, useState, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { ChevronLeft, ChevronRight, Construction } from 'lucide-react';
import SEOHelmet from '../common/SEOHelmet';
import BlogCard from './BlogCard';
import BlogSearch, { type SearchPagination } from './BlogSearch';
import { useBlog } from '../../contexts/BlogContext';
import { api } from '../../services/api';
import { BlogCategory, BlogPost } from '../../types';
import logger from '../../utils/logger';

const BlogListPage: React.FC = memo(() => {
  const { t } = useTranslation();
  const { posts, loading, error, totalPages, currentPage, fetchPosts } = useBlog();
  const [searchResults, setSearchResults] = useState<BlogPost[] | null>(null);
  const [searchPagination, setSearchPagination] = useState<SearchPagination | null>(null);
  const [searchKey, setSearchKey] = useState(0);
  const [categories, setCategories] = useState<BlogCategory[]>([]);
  const [activeCategory, setActiveCategory] = useState<string>('all');
  const isSearchActive = searchResults !== null;
  const filteredPosts = searchResults ?? posts;
  const fetchListPage = useCallback(
    (page: number) =>
      activeCategory === 'all' ? fetchPosts(page) : fetchPosts(page, activeCategory),
    [activeCategory, fetchPosts]
  );

  useEffect(() => {
    fetchListPage(1);
  }, [fetchListPage]);

  // Fetch categories from API
  useEffect(() => {
    const fetchCategories = async () => {
      try {
        const response = await api.getBlogCategories();
        setCategories(response.data as BlogCategory[]);
      } catch (err) {
        logger.warn('Failed to fetch blog categories:', err);
      }
    };
    fetchCategories();
  }, []);

  const handleSearch = useCallback(
    (results: BlogPost[]) => {
      if (results === posts) {
        // Search cleared — revert to category filter
        setSearchResults(null);
      } else {
        setActiveCategory('all');
        setSearchResults(results);
      }
    },
    [posts]
  );

  const handleCategoryChange = useCallback(
    (slug: string) => {
      setSearchResults(null);
      if (slug === activeCategory) fetchListPage(1);
      setActiveCategory(slug);
      setSearchPagination(null);
      setSearchKey((key) => key + 1);
    },
    [activeCategory, fetchListPage]
  );

  // Single click handler for the category filter row. Reads the target slug
  // from the button's data-slug attribute instead of an inline arrow closure
  // per item, so we only allocate one callback regardless of category count.
  // Non-null assertion is safe: every button that uses this handler sets
  // data-slug explicitly (see the JSX below — 'all' + categories.map cat.slug).
  const handleCategoryClick = useCallback(
    (e: React.MouseEvent<HTMLButtonElement>) => {
      handleCategoryChange(e.currentTarget.dataset.slug!);
    },
    [handleCategoryChange]
  );

  const handlePageChange = useCallback(
    (page: number) => {
      if (searchPagination) searchPagination.goTo(page);
      else fetchListPage(page);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    },
    [fetchListPage, searchPagination]
  );

  const pageNumber = searchPagination?.page ?? currentPage;
  const pageCount = searchPagination?.total ?? (isSearchActive ? 1 : totalPages);

  const featuredPost = filteredPosts.length > 0 ? filteredPosts[0] : null;
  const remainingPosts = filteredPosts.length > 1 ? filteredPosts.slice(1) : [];

  return (
    <>
      <SEOHelmet title={t('blog.seo.title')} description={t('blog.seo.description')} />

      <div className="min-h-screen bg-white dark:bg-gray-900">
        {/* Hero Section */}
        <section className="pt-28 pb-12 sm:pt-32 sm:pb-20 px-5 sm:px-6 lg:px-8">
          <div className="max-w-7xl mx-auto text-center">
            <span className="text-xs font-bold text-gray-500 dark:text-gray-400 tracking-[0.2em] uppercase">
              {t('blog.sectionLabel')}
            </span>
            <h1 className="mt-3 text-4xl sm:mt-4 sm:text-5xl md:text-7xl font-black text-gray-900 dark:text-white">
              {t('blog.title')}
            </h1>
            <p className="mt-4 text-base sm:mt-6 sm:text-lg md:text-xl font-medium text-gray-600 dark:text-gray-400 max-w-3xl mx-auto break-keep">
              {t('blog.subtitle')}
            </p>
          </div>
        </section>

        {/* Content Section */}
        <section className="py-20 px-4 sm:px-6 lg:px-8 bg-gray-50 dark:bg-gray-950">
          <div className="max-w-7xl mx-auto">
            {/* Error */}
            {error && !isSearchActive && (
              <div className="text-center text-red-700 dark:text-red-300 mb-12 text-sm">
                {error}
              </div>
            )}

            {/* Search + Category Filter — reserve vertical space regardless of load
                state so async posts/categories arrival doesn't insert content above
                the posts grid (was a CLS contributor on /insights). Inner blocks
                still only render when their data exists. */}
            <div className="min-h-34">
              {(posts.length > 0 ||
                activeCategory !== 'all' ||
                isSearchActive ||
                categories.length > 0) && (
                <>
                  <div className="max-w-md mx-auto mb-8">
                    <BlogSearch
                      key={searchKey}
                      onSearch={handleSearch}
                      onPaginationChange={setSearchPagination}
                    />
                  </div>

                  {/* Category Filter Tabs */}
                  {categories.length > 0 && (
                    <div className="flex flex-wrap justify-center gap-2 mb-16">
                      <button
                        data-slug="all"
                        aria-pressed={activeCategory === 'all'}
                        onClick={handleCategoryClick}
                        className={`px-4 py-2 text-sm font-medium rounded-full transition-all duration-200 ${
                          activeCategory === 'all'
                            ? 'bg-gray-900 dark:bg-white text-white dark:text-gray-900'
                            : 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-700'
                        }`}
                      >
                        {t('blog.allCategories')}
                      </button>
                      {categories.map((cat) => (
                        <button
                          key={cat.slug}
                          data-slug={cat.slug}
                          aria-pressed={activeCategory === cat.slug}
                          onClick={handleCategoryClick}
                          className={`px-4 py-2 text-sm font-medium rounded-full transition-all duration-200 ${
                            activeCategory === cat.slug
                              ? 'bg-gray-900 dark:bg-white text-white dark:text-gray-900'
                              : 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-700'
                          }`}
                        >
                          {cat.name}
                          {cat.count != null && (
                            <span className="ml-1.5 text-xs opacity-60">{cat.count}</span>
                          )}
                        </button>
                      ))}
                    </div>
                  )}
                </>
              )}
            </div>

            {/* Posts */}
            {loading && !isSearchActive ? (
              <div className="space-y-6">
                {/* Featured skeleton */}
                <div className="animate-pulse">
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                    <div className="bg-gray-200 dark:bg-gray-800 rounded-2xl h-64" />
                    <div className="space-y-4 py-4">
                      <div className="h-4 bg-gray-200 dark:bg-gray-800 rounded w-20" />
                      <div className="h-8 bg-gray-200 dark:bg-gray-800 rounded w-3/4" />
                      <div className="h-4 bg-gray-200 dark:bg-gray-800 rounded w-full" />
                      <div className="h-4 bg-gray-200 dark:bg-gray-800 rounded w-2/3" />
                    </div>
                  </div>
                </div>
                {/* Grid skeleton */}
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 lg:gap-8 animate-pulse">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="space-y-3">
                      <div className="bg-gray-200 dark:bg-gray-800 rounded-2xl h-48" />
                      <div className="h-4 bg-gray-200 dark:bg-gray-800 rounded w-16" />
                      <div className="h-6 bg-gray-200 dark:bg-gray-800 rounded w-3/4" />
                      <div className="h-4 bg-gray-200 dark:bg-gray-800 rounded w-full" />
                    </div>
                  ))}
                </div>
              </div>
            ) : filteredPosts.length > 0 ? (
              <>
                {/* Featured Post */}
                {featuredPost && (
                  <div className="mb-16">
                    <BlogCard post={featuredPost} featured index={0} />
                  </div>
                )}

                {/* Grid */}
                {remainingPosts.length > 0 && (
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 lg:gap-8">
                    {remainingPosts.map((post, idx) => (
                      <BlogCard key={post.id} post={post} index={idx + 1} />
                    ))}
                  </div>
                )}
              </>
            ) : isSearchActive || (activeCategory !== 'all' && !error) ? (
              <div className="text-center py-16">
                <p className="text-lg text-gray-500 dark:text-gray-400">
                  {t('blog.noSearchResults')}
                </p>
              </div>
            ) : (
              !loading &&
              !error && (
                <div className="text-center py-24">
                  <span className="text-xs font-bold text-gray-500 dark:text-gray-400 tracking-[0.2em] uppercase">
                    {t('blog.comingSoonLabel')}
                  </span>
                  <h2 className="mt-4 text-4xl sm:text-5xl font-black text-gray-900 dark:text-white mb-4">
                    {t('blog.comingSoon')}
                  </h2>
                  <p className="text-base sm:text-lg sm:leading-7 text-gray-600 dark:text-gray-400 max-w-md mx-auto leading-relaxed break-keep">
                    {t('blog.comingSoonDescription')}
                  </p>
                  <Construction
                    className="w-20 h-20 text-gray-300 dark:text-gray-600 mx-auto mt-8"
                    aria-hidden="true"
                  />
                </div>
              )
            )}

            {/* Pagination */}
            {pageCount > 1 && (!loading || isSearchActive) && (
              <div className="flex items-center justify-center gap-6 mt-20">
                <button
                  onClick={() => handlePageChange(pageNumber - 1)}
                  disabled={pageNumber <= 1}
                  className="inline-flex items-center px-6 py-3 text-sm font-bold text-gray-600 dark:text-gray-400 rounded-2xl border-2 border-gray-200 dark:border-gray-700 hover:border-gray-900 dark:hover:border-white disabled:opacity-30 disabled:cursor-not-allowed transition-all duration-300"
                >
                  <ChevronLeft className="w-4 h-4 mr-1" />
                  {t('blog.previousPage')}
                </button>

                <span className="text-sm font-bold text-gray-500 dark:text-gray-400 tabular-nums">
                  {t('blog.pageOf', {
                    current: pageNumber,
                    total: pageCount,
                  })}
                </span>

                <button
                  onClick={() => handlePageChange(pageNumber + 1)}
                  disabled={pageNumber >= pageCount}
                  className="inline-flex items-center px-6 py-3 text-sm font-bold text-gray-600 dark:text-gray-400 rounded-2xl border-2 border-gray-200 dark:border-gray-700 hover:border-gray-900 dark:hover:border-white disabled:opacity-30 disabled:cursor-not-allowed transition-all duration-300"
                >
                  {t('blog.nextPage')}
                  <ChevronRight className="w-4 h-4 ml-1" />
                </button>
              </div>
            )}
          </div>
        </section>
      </div>
    </>
  );
});

BlogListPage.displayName = 'BlogListPage';

export default BlogListPage;
