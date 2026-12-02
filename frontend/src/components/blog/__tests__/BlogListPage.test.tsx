import React from 'react';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { vi } from 'vitest';
import { MemoryRouter } from 'react-router';
import { HelmetProvider } from 'react-helmet-async';
import BlogListPage from '../BlogListPage';

// Override global i18n mock — this test needs custom t() behavior
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => {
      if (params) return `${key}:${JSON.stringify(params)}`;
      return key;
    },
    i18n: { language: 'ko', changeLanguage: vi.fn() },
  }),
  initReactI18next: { type: '3rdParty', init: vi.fn() },
}));

const mockFetchPosts = vi.fn();
const mockBlogContext = {
  posts: [] as Record<string, unknown>[],
  currentPost: null,
  loading: false,
  error: null as string | null,
  totalPages: 1,
  currentPage: 1,
  fetchPosts: mockFetchPosts,
  fetchPostById: vi.fn(),
  clearCurrentPost: vi.fn(),
};

vi.mock('../../../contexts/BlogContext', () => ({
  useBlog: () => mockBlogContext,
}));

// Capture onSearch callback to simulate search filtering
let capturedOnSearch: ((results: Record<string, unknown>[]) => void) | null = null;

vi.mock('../BlogSearch', () => ({
  default: ({ onSearch }: { onSearch: (results: Record<string, unknown>[]) => void }) => {
    capturedOnSearch = onSearch;
    return (
      <input
        data-testid="blog-search"
        onChange={() => onSearch([])}
        placeholder="blog.searchPlaceholder"
      />
    );
  },
}));

// Mock api for category fetching
const mockGetBlogCategories = vi.fn().mockResolvedValue({
  data: [
    { slug: 'ai', name: 'AI', count: 3 },
    { slug: 'ml', name: 'ML', count: 2 },
  ],
});
vi.mock('../../../services/api', () => ({
  api: { getBlogCategories: (...args: unknown[]) => mockGetBlogCategories(...args) },
}));

// Mock logger
vi.mock('../../../utils/logger', () => ({
  default: { warn: vi.fn(), error: vi.fn(), info: vi.fn(), debug: vi.fn() },
}));

vi.mock('../BlogCard', () => ({
  default: ({ post, featured }: { post: { title: string }; featured?: boolean }) => (
    <div data-testid={featured ? 'blog-card-featured' : 'blog-card'}>{post.title}</div>
  ),
}));

const makePosts = (count: number, category = 'ai') =>
  Array.from({ length: count }, (_, i) => ({
    id: i + 1,
    title: `Post ${i + 1}`,
    content: '',
    description: '',
    author: '',
    date: '',
    slug: `post-${i + 1}`,
    category: i % 2 === 0 ? category : 'ml',
  }));

describe('BlogListPage', () => {
  const renderPage = () =>
    render(
      <HelmetProvider>
        <MemoryRouter>
          <BlogListPage />
        </MemoryRouter>
      </HelmetProvider>
    );

  beforeEach(() => {
    vi.clearAllMocks();
    mockBlogContext.posts = [];
    mockBlogContext.loading = false;
    mockBlogContext.error = null;
    mockBlogContext.totalPages = 1;
    mockBlogContext.currentPage = 1;
    capturedOnSearch = null;
  });

  it('renders page title and subtitle', () => {
    renderPage();
    expect(screen.getByText('blog.title')).toBeInTheDocument();
    expect(screen.getByText('blog.subtitle')).toBeInTheDocument();
  });

  it('calls fetchPosts on mount', () => {
    renderPage();
    expect(mockFetchPosts).toHaveBeenCalledWith(1);
  });

  it('shows coming soon state when no posts', () => {
    renderPage();
    expect(screen.getByText('blog.comingSoon')).toBeInTheDocument();
    expect(screen.getByText('blog.comingSoonDescription')).toBeInTheDocument();
  });

  it('renders blog cards when posts exist', () => {
    mockBlogContext.posts = makePosts(1) as never[];

    renderPage();
    expect(screen.getByText('Post 1')).toBeInTheDocument();
  });

  it('shows error message when error exists', () => {
    mockBlogContext.error = 'Failed to load';
    renderPage();
    expect(screen.getByText('Failed to load')).toBeInTheDocument();
  });

  it('does not show pagination when only 1 page', () => {
    renderPage();
    expect(screen.queryByText('blog.previousPage')).not.toBeInTheDocument();
  });

  it('shows pagination when multiple pages', () => {
    mockBlogContext.totalPages = 3;
    mockBlogContext.currentPage = 2;
    renderPage();
    expect(screen.getByText('blog.previousPage')).toBeInTheDocument();
    expect(screen.getByText('blog.nextPage')).toBeInTheDocument();
  });

  it('shows loading state', () => {
    mockBlogContext.loading = true;
    renderPage();
    // Loading shows skeleton cards inline; page title remains visible
    expect(screen.getByText('blog.title')).toBeInTheDocument();
    // Skeleton placeholder should be present (animate-pulse container)
    const skeletons = document.querySelectorAll('.animate-pulse');
    expect(skeletons.length).toBeGreaterThan(0);
  });

  it('renders featured post as first post and remaining in grid', () => {
    mockBlogContext.posts = makePosts(4) as never[];
    renderPage();

    // First post should be featured
    expect(screen.getByTestId('blog-card-featured')).toBeInTheDocument();
    expect(screen.getByTestId('blog-card-featured')).toHaveTextContent('Post 1');

    // Remaining 3 posts should be regular cards
    const regularCards = screen.getAllByTestId('blog-card');
    expect(regularCards).toHaveLength(3);
  });

  it('does not show remaining posts grid when only 1 post', () => {
    mockBlogContext.posts = makePosts(1) as never[];
    renderPage();

    expect(screen.getByTestId('blog-card-featured')).toBeInTheDocument();
    expect(screen.queryAllByTestId('blog-card')).toHaveLength(0);
  });

  it('shows search bar when posts exist', () => {
    mockBlogContext.posts = makePosts(2) as never[];
    renderPage();

    expect(screen.getByTestId('blog-search')).toBeInTheDocument();
  });

  it('does not show search bar when no posts', () => {
    renderPage();
    expect(screen.queryByTestId('blog-search')).not.toBeInTheDocument();
  });

  it('disables previous button on first page', () => {
    mockBlogContext.totalPages = 3;
    mockBlogContext.currentPage = 1;
    mockBlogContext.posts = makePosts(1) as never[];
    renderPage();

    const prevButton = screen.getByText('blog.previousPage').closest('button');
    expect(prevButton).toBeDisabled();
  });

  it('disables next button on last page', () => {
    mockBlogContext.totalPages = 3;
    mockBlogContext.currentPage = 3;
    mockBlogContext.posts = makePosts(1) as never[];
    renderPage();

    const nextButton = screen.getByText('blog.nextPage').closest('button');
    expect(nextButton).toBeDisabled();
  });

  it('calls fetchPosts with next page and scrolls to top when clicking next', () => {
    mockBlogContext.totalPages = 3;
    mockBlogContext.currentPage = 1;
    mockBlogContext.posts = makePosts(1) as never[];
    renderPage();

    const nextButton = screen.getByText('blog.nextPage');
    fireEvent.click(nextButton);

    expect(mockFetchPosts).toHaveBeenCalledWith(2);
    expect(window.scrollTo).toHaveBeenCalledWith({ top: 0, behavior: 'smooth' });
  });

  it('calls fetchPosts with previous page when clicking previous', () => {
    mockBlogContext.totalPages = 3;
    mockBlogContext.currentPage = 2;
    mockBlogContext.posts = makePosts(1) as never[];
    renderPage();

    const prevButton = screen.getByText('blog.previousPage');
    fireEvent.click(prevButton);

    expect(mockFetchPosts).toHaveBeenCalledWith(1);
  });

  it('displays page indicator with current and total pages', () => {
    mockBlogContext.totalPages = 5;
    mockBlogContext.currentPage = 3;
    mockBlogContext.posts = makePosts(1) as never[];
    renderPage();

    expect(screen.getByText('blog.pageOf:{"current":3,"total":5}')).toBeInTheDocument();
  });

  it('shows error and posts together when error exists but posts loaded', () => {
    mockBlogContext.error = 'Partial load error';
    mockBlogContext.posts = makePosts(2) as never[];
    renderPage();

    expect(screen.getByText('Partial load error')).toBeInTheDocument();
    expect(screen.getByTestId('blog-card-featured')).toBeInTheDocument();
  });

  it('updates filtered posts when onSearch is called', () => {
    mockBlogContext.posts = makePosts(3) as never[];
    renderPage();

    // Initially 3 posts visible (1 featured + 2 regular)
    expect(screen.getByTestId('blog-card-featured')).toBeInTheDocument();
    expect(screen.getAllByTestId('blog-card')).toHaveLength(2);

    // Simulate search filtering to 1 result
    act(() => {
      if (capturedOnSearch) {
        capturedOnSearch([makePosts(3)[0]]);
      }
    });

    // Now only 1 post should be visible (featured only, no regular)
    expect(screen.getByTestId('blog-card-featured')).toBeInTheDocument();
    expect(screen.queryAllByTestId('blog-card')).toHaveLength(0);
  });

  it('hides ordinary pagination when a search returns one result', () => {
    mockBlogContext.posts = makePosts(3);
    mockBlogContext.totalPages = 4;
    renderPage();
    act(() => capturedOnSearch?.([mockBlogContext.posts[0]]));
    expect(screen.queryByText('blog.nextPage')).not.toBeInTheDocument();
  });

  it('shows no results message when search returns empty results', () => {
    mockBlogContext.posts = makePosts(3) as never[];
    renderPage();

    // Simulate search returning 0 results
    act(() => {
      if (capturedOnSearch) {
        capturedOnSearch([]);
      }
    });

    expect(screen.getByText('blog.noSearchResults')).toBeInTheDocument();
  });

  it('renders section label text', () => {
    renderPage();
    expect(screen.getByText('blog.sectionLabel')).toBeInTheDocument();
  });

  describe('Category Filter', () => {
    beforeEach(() => {
      mockGetBlogCategories.mockResolvedValue({
        data: [
          { slug: 'ai', name: 'AI', count: 3 },
          { slug: 'ml', name: 'ML', count: 2 },
        ],
      });
    });

    it('shows the list failure without claiming the category is empty', async () => {
      mockBlogContext.error = 'List unavailable';
      renderPage();
      fireEvent.click(await screen.findByText('AI'));

      expect(screen.getByText('List unavailable')).toBeInTheDocument();
      expect(screen.queryByText('blog.noSearchResults')).not.toBeInTheDocument();
    });

    it('shows the list failure only after successful search results are cleared', async () => {
      mockBlogContext.error = 'List unavailable';
      renderPage();
      await screen.findByText('AI');
      act(() => capturedOnSearch?.(makePosts(1)));

      expect(screen.getByTestId('blog-card-featured')).toBeInTheDocument();
      expect(screen.queryByText('List unavailable')).not.toBeInTheDocument();

      act(() => capturedOnSearch?.(mockBlogContext.posts));
      expect(screen.getByText('List unavailable')).toBeInTheDocument();
    });

    it('fetches and displays category tabs', async () => {
      mockBlogContext.posts = makePosts(4) as never[];
      renderPage();

      await screen.findByText('AI');
      expect(screen.getByText('ML')).toBeInTheDocument();
      expect(screen.getByText('blog.allCategories')).toBeInTheDocument();
    });

    it('reloads page one when the active category is selected again', async () => {
      renderPage();
      const category = await screen.findByText('AI');
      fireEvent.click(category);
      mockFetchPosts.mockClear();
      fireEvent.click(category);
      expect(mockFetchPosts.mock.calls).toEqual([[1, 'ai']]);
    });

    it('requests category pages even when the current list contains no matches', async () => {
      mockBlogContext.posts = makePosts(1, 'ml');
      mockBlogContext.totalPages = 2;
      renderPage();
      fireEvent.click(await screen.findByText('AI'));
      expect(screen.getByRole('button', { name: /AI/, pressed: true })).toBeInTheDocument();
      expect(mockFetchPosts).toHaveBeenLastCalledWith(1, 'ai');
      fireEvent.click(screen.getByText('blog.nextPage'));
      expect(mockFetchPosts).toHaveBeenLastCalledWith(2, 'ai');
      fireEvent.click(screen.getByText('blog.allCategories'));
      expect(mockFetchPosts).toHaveBeenLastCalledWith(1);
    });

    it('shows all posts when "all" tab clicked', async () => {
      mockBlogContext.posts = makePosts(4) as never[];
      renderPage();

      // First filter by AI
      const aiButton = await screen.findByText('AI');
      act(() => {
        fireEvent.click(aiButton);
      });

      // Then click All
      act(() => {
        fireEvent.click(screen.getByText('blog.allCategories'));
      });

      const cards = screen.getAllByTestId(/blog-card/);
      // featured (1) + remaining grid cards
      expect(cards.length).toBe(4);
    });

    it('handles category fetch failure gracefully', async () => {
      mockGetBlogCategories.mockRejectedValueOnce(new Error('API error'));
      mockBlogContext.posts = makePosts(3) as never[];
      renderPage();

      // Should still render posts without category tabs
      expect(screen.getAllByTestId(/blog-card/).length).toBe(3);
    });

    it('resets category filter when search is performed', async () => {
      mockBlogContext.posts = makePosts(4) as never[];
      renderPage();

      // Select AI category
      const aiButton = await screen.findByText('AI');
      act(() => {
        fireEvent.click(aiButton);
      });

      // Perform search — should reset to 'all'
      act(() => {
        if (capturedOnSearch) {
          capturedOnSearch(makePosts(2));
        }
      });

      expect(screen.getAllByTestId(/blog-card/).length).toBe(2);
    });

    it('reverts to category filter when search cleared with same posts reference (line 59)', async () => {
      const posts = makePosts(4);
      mockBlogContext.posts = posts as never[];
      await act(async () => {
        renderPage();
      });

      // Perform search first
      act(() => {
        if (capturedOnSearch) capturedOnSearch(makePosts(1));
      });
      expect(screen.getAllByTestId(/blog-card/).length).toBe(1);

      // Clear search — pass same posts reference back
      act(() => {
        if (capturedOnSearch) capturedOnSearch(posts as never[]);
      });

      // Should revert to all posts
      expect(screen.getAllByTestId(/blog-card/).length).toBe(4);
    });
  });
});
