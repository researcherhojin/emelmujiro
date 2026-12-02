import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { Save, Eye, EyeOff, ArrowLeft } from 'lucide-react';
import { useLocalizedPath } from '../../hooks/useLocalizedPath';
import { useToast } from '../../hooks/useToast';
import { useAuth } from '../../contexts/AuthContext';
import { api } from '../../services/api';
import logger from '../../utils/logger';
import TipTapEditor from './TipTapEditor';
import Toast from '../common/Toast';
import SEOHelmet from '../common/SEOHelmet';
import { sanitizeBlogHtml } from '../../utils/sanitizeBlogHtml';

interface PostMeta {
  title: string;
  description: string;
  category: string;
  tags: string;
  image_url: string;
  is_published: boolean;
}

const CATEGORY_KEYS = [
  { value: 'ai', labelKey: 'blogEditor.categoryAi' },
  { value: 'ml', labelKey: 'blogEditor.categoryMl' },
  { value: 'ds', labelKey: 'blogEditor.categoryDs' },
  { value: 'nlp', labelKey: 'blogEditor.categoryNlp' },
  { value: 'cv', labelKey: 'blogEditor.categoryCv' },
  { value: 'rl', labelKey: 'blogEditor.categoryRl' },
  { value: 'education', labelKey: 'blogEditor.categoryEducation' },
  { value: 'career', labelKey: 'blogEditor.categoryCareer' },
  { value: 'project', labelKey: 'blogEditor.categoryProject' },
  { value: 'other', labelKey: 'blogEditor.categoryOther' },
] as const;

const FIELD_BASE_CLASS =
  'rounded-lg text-sm border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 dark:text-gray-200 focus:outline-hidden focus:ring-2 focus:ring-blue-500';

/**
 * English-translation state of the post being edited, from the read API.
 * 'current': the English page is served; a Korean title/description/body edit
 * saved here withdraws it until the translation is updated in Django admin.
 * 'outdated': it is already withdrawn for that reason.
 */
type TranslationState = 'none' | 'current' | 'outdated';

const PostEditor: React.FC<{ id?: string }> = ({ id }) => {
  const { t } = useTranslation();
  const { localizedNavigate } = useLocalizedPath();
  const { user } = useAuth();
  const isEditMode = Boolean(id);

  const [meta, setMeta] = useState<PostMeta>({
    title: '',
    description: '',
    category: 'ai',
    tags: '',
    image_url: '',
    is_published: true,
  });
  const [apiCategories, setApiCategories] = useState<{ value: string; label: string }[] | null>(
    null
  );
  const [contentHtml, setContentHtml] = useState('');
  const [contentText, setContentText] = useState('');
  const [initialContent, setInitialContent] = useState('');
  const [showPreview, setShowPreview] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loadState, setLoadState] = useState<'loading' | 'ready' | 'failed'>(
    isEditMode ? 'loading' : 'ready'
  );
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [translationState, setTranslationState] = useState<TranslationState>('none');
  const mounted = useRef(false);
  const navigateTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const { toast, showToast } = useToast();

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (navigateTimerRef.current) {
        clearTimeout(navigateTimerRef.current);
      }
    };
  }, []);

  // Fetch categories from API (fallback to hardcoded list)
  useEffect(() => {
    const loadCategories = async () => {
      try {
        const response = await api.getBlogCategories();
        const data = response.data;
        if (data.length > 0) {
          setApiCategories(data.map((cat) => ({ value: cat.slug, label: cat.name })));
        }
      } catch {
        // Keep fallback categories
      }
    };
    loadCategories();
  }, []);

  // Load existing post in edit mode
  useEffect(() => {
    if (!id) return;
    let active = true;
    const loadPost = async () => {
      try {
        const response = await api.getBlogPost(id);
        if (!active) return;
        const post = response.data;
        setMeta({
          title: post.title,
          description: post.description || '',
          category: post.category || 'ai',
          tags: post.tags?.join(', ') || '',
          image_url: post.image_url || '',
          is_published: post.is_published ?? true,
        });
        setTranslationState(
          post.is_translated ? 'current' : post.translation_outdated ? 'outdated' : 'none'
        );
        setInitialContent(post.content_html || post.content || '');
        setContentHtml(post.content_html || '');
        setContentText(post.content || '');
      } catch (error) {
        if (!active) return;
        logger.error('Failed to load post:', error);
        setLoadState('failed');
        return;
      }
      setLoadState('ready');
    };
    loadPost();
    return () => {
      active = false;
    };
  }, [id, loadAttempt]);

  const handleMetaChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>
  ) => {
    const { name, value } = e.target;
    setMeta((prev) => ({ ...prev, [name]: value }));
  };

  const handleEditorChange = useCallback((html: string, text: string) => {
    setContentHtml(html);
    setContentText(text);
  }, []);

  const handleSave = async () => {
    if (!meta.title.trim()) {
      showToast(t('blogEditor.titleRequired', 'Title is required'), 'error');
      return;
    }
    if (!contentText.trim()) {
      showToast(t('blogEditor.contentRequired', 'Content is required'), 'error');
      return;
    }

    setSaving(true);
    try {
      const data = {
        title: meta.title,
        description: meta.description || contentText.substring(0, 150),
        content: contentText,
        content_html: contentHtml,
        category: meta.category,
        tags: meta.tags
          ? meta.tags
              .split(',')
              .map((tag) => tag.trim())
              .filter(Boolean)
          : [],
        image_url: meta.image_url || null,
        is_published: meta.is_published,
      };

      if (isEditMode && id) {
        await api.updateBlogPost(id, data);
      } else {
        await api.createBlogPost(data);
      }

      if (!mounted.current) return;
      showToast(
        isEditMode
          ? t('blogEditor.postUpdated', 'Post updated')
          : t('blogEditor.postSaved', 'Post saved'),
        'success'
      );
      navigateTimerRef.current = setTimeout(() => localizedNavigate('/insights'), 500);
    } catch (error) {
      if (!mounted.current) return;
      logger.error('Failed to save post:', error);
      showToast(t('blogEditor.saveError', 'Failed to save'), 'error');
      setSaving(false);
    }
  };

  // Auth check: admin only
  const isAdmin = user?.role === 'admin';
  if (!user || !isAdmin) {
    // Crawlers always land here (no session); without noindex this
    // near-empty 200 is reported as a soft 404.
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
        <SEOHelmet title={t('blogEditor.adminRequired')} robots="noindex, nofollow" />
        <div className="max-w-4xl mx-auto px-4 py-12 text-center">
          <h2 className="text-2xl font-bold mb-4 dark:text-white">
            {t('blogEditor.adminRequired')}
          </h2>
          <p className="text-gray-600 dark:text-gray-400 mb-8">
            {t('blogEditor.adminDescription')}
          </p>
          <button
            onClick={() => localizedNavigate('/insights')}
            className="bg-gray-600 text-white px-4 py-2 rounded hover:bg-gray-700"
          >
            {t('blogEditor.backToBlog', 'Back to Blog')}
          </button>
        </div>
      </div>
    );
  }

  if (loadState === 'failed') {
    return (
      <div className="min-h-screen py-24 text-center">
        <p role="alert">{t('blogEditor.loadError', 'Failed to load post')}</p>
        <button
          className="mt-3 underline"
          onClick={() => {
            setLoadState('loading');
            setLoadAttempt((attempt) => attempt + 1);
          }}
        >
          {t('errorBoundary.retry')}
        </button>
      </div>
    );
  }

  if (loadState === 'loading') {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-950 flex items-center justify-center">
        <div className="text-gray-500 dark:text-gray-400">{t('blogEditor.loadingPost')}</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      {/* Toast */}
      {toast && <Toast message={toast.message} type={toast.type} />}

      <div className="max-w-5xl mx-auto px-4 py-8">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <button
            onClick={() => localizedNavigate('/insights')}
            className="flex items-center gap-2 text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white transition-colors"
          >
            <ArrowLeft className="w-5 h-5" />
            <span>{t('common.back', 'Back')}</span>
          </button>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMeta((prev) => ({ ...prev, is_published: !prev.is_published }))}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm font-medium transition-colors ${
                meta.is_published
                  ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
                  : 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400'
              }`}
            >
              {meta.is_published ? (
                <>
                  <Eye className="w-4 h-4" />
                  {t('blogEditor.published', 'Published')}
                </>
              ) : (
                <>
                  <EyeOff className="w-4 h-4" />
                  {t('blogEditor.draft', 'Draft')}
                </>
              )}
            </button>
            <button
              onClick={() => setShowPreview(!showPreview)}
              className="px-3 py-1.5 rounded-lg text-sm font-medium bg-gray-100 dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-700 transition-colors"
            >
              {showPreview ? t('blogEditor.editor') : t('blogEditor.preview')}
            </button>
            <button
              onClick={handleSave}
              disabled={saving}
              className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-sm font-medium bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 transition-colors"
            >
              <Save className="w-4 h-4" />
              {saving
                ? t('blogEditor.saving', 'Saving...')
                : isEditMode
                  ? t('blogEditor.update', 'Update')
                  : t('common.save')}
            </button>
          </div>
        </div>

        {showPreview && (
          /* Preview Mode */
          <div className="bg-white dark:bg-gray-900 rounded-lg shadow-xs border border-gray-200 dark:border-gray-700 p-8">
            {meta.image_url && (
              <img
                src={meta.image_url}
                alt={meta.title}
                className="w-full h-64 object-cover rounded-xl mb-6"
              />
            )}
            <h1 className="text-3xl font-bold mb-4 dark:text-white">
              {meta.title || t('blogEditor.untitled')}
            </h1>
            {meta.description && (
              <p className="text-gray-500 dark:text-gray-400 mb-6">{meta.description}</p>
            )}
            {contentHtml ? (
              <div
                className="prose prose-lg prose-gray dark:prose-invert max-w-none"
                dangerouslySetInnerHTML={{ __html: sanitizeBlogHtml(contentHtml) }}
              />
            ) : (
              <p className="whitespace-pre-wrap">{contentText}</p>
            )}
          </div>
        )}
        <div hidden={showPreview} className="space-y-6">
          {translationState !== 'none' && (
            <p
              role="note"
              className="px-4 py-3 rounded-lg text-sm bg-amber-50 text-amber-800 dark:bg-amber-900/20 dark:text-amber-300"
            >
              {translationState === 'current'
                ? t('blogEditor.translationCurrent')
                : t('blogEditor.translationOutdated')}
            </p>
          )}
          {/* Title */}
          <input
            type="text"
            name="title"
            value={meta.title}
            onChange={handleMetaChange}
            placeholder={t('blogEditor.enterTitle', 'Enter title...')}
            className="w-full text-3xl font-bold bg-transparent border-none outline-hidden placeholder-gray-300 dark:placeholder-gray-600 dark:text-white"
          />

          {/* Metadata row */}
          <div className="flex flex-wrap gap-3">
            <select
              name="category"
              value={meta.category}
              onChange={handleMetaChange}
              className={`px-3 py-1.5 ${FIELD_BASE_CLASS}`}
            >
              {apiCategories
                ? apiCategories.map((cat) => (
                    <option key={cat.value} value={cat.value}>
                      {cat.label}
                    </option>
                  ))
                : CATEGORY_KEYS.map((cat) => (
                    <option key={cat.value} value={cat.value}>
                      {t(cat.labelKey)}
                    </option>
                  ))}
            </select>
            <input
              type="text"
              name="tags"
              value={meta.tags}
              onChange={handleMetaChange}
              placeholder={t('blogEditor.tagsPlaceholder', 'Tags (comma-separated)')}
              className={`flex-1 min-w-50 px-3 py-1.5 ${FIELD_BASE_CLASS}`}
            />
          </div>

          {/* Description / Excerpt */}
          <textarea
            name="description"
            value={meta.description}
            onChange={handleMetaChange}
            placeholder={t(
              'blogEditor.excerptPlaceholder',
              'Brief description (auto-generated if empty)'
            )}
            rows={2}
            className={`w-full px-3 py-2 resize-none ${FIELD_BASE_CLASS}`}
          />

          {/* Image URL */}
          <input
            type="text"
            name="image_url"
            value={meta.image_url}
            onChange={handleMetaChange}
            placeholder={t('blogEditor.imageUrlPlaceholder', 'Cover image URL (optional)')}
            className={`w-full px-3 py-1.5 ${FIELD_BASE_CLASS}`}
          />

          {/* TipTap Editor */}
          <TipTapEditor content={initialContent} onChange={handleEditorChange} />
        </div>
      </div>
    </div>
  );
};

const BlogEditor: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  return <PostEditor key={id} id={id} />;
};

export default BlogEditor;
