import React from 'react';
import { render, screen } from '@testing-library/react';
import MarkdownRenderer from '../MarkdownRenderer';

describe('MarkdownRenderer', () => {
  it('renders markdown headings, paragraphs, and GFM tables', () => {
    const markdown = [
      '# Title',
      '',
      'A ~~struck~~ paragraph.',
      '',
      '| Col A | Col B |',
      '| --- | --- |',
      '| 1 | 2 |',
    ].join('\n');

    const { container } = render(<MarkdownRenderer content={markdown} />);
    expect(screen.getByRole('heading', { level: 1, name: 'Title' })).toBeInTheDocument();
    expect(container.querySelector('del')).toHaveTextContent('struck');
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('Col A')).toBeInTheDocument();
  });
});
