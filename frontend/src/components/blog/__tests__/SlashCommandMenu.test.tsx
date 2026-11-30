import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';

import type { Editor } from '@tiptap/react';
import SlashCommandMenu from '../SlashCommandMenu';

type EditorEventHandler = () => void;

function createMockEditor(initialText = '', from = 0) {
  const listeners: Record<string, Set<EditorEventHandler>> = {};
  const calledMethods: Array<{ method: string; args: unknown[] }> = [];

  const createChain = (): unknown =>
    new Proxy(
      { run: vi.fn() },
      {
        get(target, prop: string) {
          if (prop === 'run') return target.run;
          return vi.fn((...args: unknown[]) => {
            calledMethods.push({ method: prop, args });
            return createChain();
          });
        },
      }
    );

  const editor = {
    state: {
      selection: {
        from,
        $anchor: {
          parent: { textContent: initialText },
          parentOffset: initialText.length,
        },
      },
    },
    view: {
      coordsAtPos: vi.fn().mockReturnValue({ top: 100, bottom: 120, left: 60 }),
      dom: {
        getBoundingClientRect: vi.fn().mockReturnValue({ top: 40, left: 20 }),
      },
    },
    chain: vi.fn(() => createChain()),
    on: vi.fn((event: string, handler: EditorEventHandler) => {
      listeners[event] ??= new Set();
      listeners[event].add(handler);
    }),
    off: vi.fn((event: string, handler: EditorEventHandler) => {
      listeners[event]?.delete(handler);
    }),
    emitUpdate(text: string, cursorFrom = text.length) {
      this.state.selection.from = cursorFrom;
      this.state.selection.$anchor.parent.textContent = text;
      this.state.selection.$anchor.parentOffset = text.length;
      listeners.update?.forEach((handler) => handler());
    },
    calledMethods,
  };

  return editor;
}

describe('SlashCommandMenu', () => {
  const mockOnImageUpload = vi.fn().mockResolvedValue('/media/slash.jpg');

  beforeEach(() => {
    vi.clearAllMocks();
    mockOnImageUpload.mockResolvedValue('/media/slash.jpg');
  });

  it('opens on slash input, positions near cursor, and closes when slash is removed', () => {
    const mockEditor = createMockEditor();
    const { container } = render(
      <SlashCommandMenu
        editor={mockEditor as unknown as Editor}
        onImageUpload={mockOnImageUpload}
      />
    );

    expect(screen.queryByText('blogEditor.toolbar.heading1')).not.toBeInTheDocument();

    act(() => {
      mockEditor.emitUpdate('hello /', 7);
    });

    expect(screen.getByText('blogEditor.toolbar.heading1')).toBeInTheDocument();
    const menu = container.querySelector('.absolute') as HTMLDivElement;
    expect(menu.style.top).toBe('88px');
    expect(menu.style.left).toBe('40px');

    act(() => {
      mockEditor.emitUpdate('hello', 5);
    });

    expect(screen.queryByText('blogEditor.toolbar.heading1')).not.toBeInTheDocument();
  });

  it('filters items case-insensitively across title and description', () => {
    const mockEditor = createMockEditor();
    render(
      <SlashCommandMenu
        editor={mockEditor as unknown as Editor}
        onImageUpload={mockOnImageUpload}
      />
    );

    act(() => {
      mockEditor.emitUpdate('/DIVIDER', 8);
    });

    expect(screen.getByText('blogEditor.toolbar.horizontalRule')).toBeInTheDocument();
    expect(screen.queryByText('blogEditor.toolbar.heading1')).not.toBeInTheDocument();

    // Non-matching query hides menu cleanly
    act(() => {
      mockEditor.emitUpdate('/nonexistent-item', 17);
    });
    expect(screen.queryByText('blogEditor.toolbar.horizontalRule')).not.toBeInTheDocument();
  });

  it('supports keyboard navigation, Enter execution, Escape closing, and ignores unrelated keys', () => {
    const mockEditor = createMockEditor();
    render(
      <SlashCommandMenu
        editor={mockEditor as unknown as Editor}
        onImageUpload={mockOnImageUpload}
      />
    );

    act(() => {
      mockEditor.emitUpdate('/heading', 8);
    });

    // ArrowUp wraps to the last matching item (heading3), ArrowDown wraps back to heading1, then heading2
    fireEvent.keyDown(document, { key: 'ArrowUp' });
    fireEvent.keyDown(document, { key: 'ArrowDown' });
    fireEvent.keyDown(document, { key: 'ArrowDown' });
    fireEvent.keyDown(document, { key: 'a' });
    fireEvent.keyDown(document, { key: 'Enter' });

    expect(mockEditor.calledMethods).toContainEqual({
      method: 'deleteRange',
      args: [{ from: 0, to: 8 }],
    });
    expect(mockEditor.calledMethods).toContainEqual({
      method: 'toggleHeading',
      args: [{ level: 2 }],
    });
    expect(screen.queryByText('blogEditor.toolbar.heading1')).not.toBeInTheDocument();

    // Reopen and dismiss with Escape
    act(() => {
      mockEditor.emitUpdate('/', 1);
    });
    expect(screen.getByText('blogEditor.toolbar.heading1')).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByText('blogEditor.toolbar.heading1')).not.toBeInTheDocument();
  });

  it('executes every formatting command on click and updates highlight on hover', () => {
    const commandAssertions: Array<{ title: string; method: string; args: unknown[] }> = [
      { title: 'blogEditor.toolbar.heading1', method: 'toggleHeading', args: [{ level: 1 }] },
      { title: 'blogEditor.toolbar.heading2', method: 'toggleHeading', args: [{ level: 2 }] },
      { title: 'blogEditor.toolbar.heading3', method: 'toggleHeading', args: [{ level: 3 }] },
      { title: 'blogEditor.toolbar.bulletList', method: 'toggleBulletList', args: [] },
      { title: 'blogEditor.toolbar.orderedList', method: 'toggleOrderedList', args: [] },
      { title: 'blogEditor.toolbar.taskList', method: 'toggleTaskList', args: [] },
      { title: 'blogEditor.toolbar.blockquote', method: 'toggleBlockquote', args: [] },
      { title: 'blogEditor.toolbar.codeBlock', method: 'toggleCodeBlock', args: [] },
      { title: 'blogEditor.toolbar.horizontalRule', method: 'setHorizontalRule', args: [] },
    ];

    const mockEditor = createMockEditor();
    render(
      <SlashCommandMenu
        editor={mockEditor as unknown as Editor}
        onImageUpload={mockOnImageUpload}
      />
    );

    for (const { title, method, args } of commandAssertions) {
      mockEditor.calledMethods.length = 0;
      act(() => {
        mockEditor.emitUpdate('/', 1);
      });
      const button = screen.getByText(title).closest('button')!;
      fireEvent.mouseEnter(button);
      expect(button.className).toContain('bg-blue-50');
      fireEvent.click(button);
      expect(mockEditor.calledMethods).toContainEqual({ method, args });
    }
  });

  it('deletes slash text only once when inserting an image and handles upload outcomes', async () => {
    const mockEditor = createMockEditor();
    render(
      <SlashCommandMenu
        editor={mockEditor as unknown as Editor}
        onImageUpload={mockOnImageUpload}
      />
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const clickSpy = vi.spyOn(fileInput, 'click');

    act(() => {
      mockEditor.emitUpdate('hi /ima', 7);
    });

    fireEvent.click(screen.getByText('blogEditor.toolbar.image').closest('button')!);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    clickSpy.mockRestore();

    // Selecting a file uploads and inserts without deleting another character
    const file = new File(['pixels'], 'photo.png', { type: 'image/png' });
    Object.defineProperty(fileInput, 'files', { value: [file], writable: true });
    fireEvent.change(fileInput);

    await waitFor(() => {
      expect(mockOnImageUpload).toHaveBeenCalledWith(file);
    });
    await waitFor(() => {
      expect(mockEditor.calledMethods).toContainEqual({
        method: 'setImage',
        args: [{ src: '/media/slash.jpg' }],
      });
    });

    const deleteCalls = mockEditor.calledMethods.filter((entry) => entry.method === 'deleteRange');
    expect(deleteCalls).toHaveLength(1);
    expect(deleteCalls[0].args).toEqual([{ from: 3, to: 7 }]);
    expect(fileInput.value).toBe('');

    // Empty file selection is a no-op
    Object.defineProperty(fileInput, 'files', { value: [], writable: true });
    fireEvent.change(fileInput);
    expect(mockOnImageUpload).toHaveBeenCalledTimes(1);

    // Failed upload returning null does not call setImage
    mockEditor.calledMethods.length = 0;
    mockOnImageUpload.mockResolvedValueOnce(null);
    Object.defineProperty(fileInput, 'files', { value: [file], writable: true });
    fireEvent.change(fileInput);

    await waitFor(() => {
      expect(mockOnImageUpload).toHaveBeenCalledTimes(2);
    });
    expect(mockEditor.calledMethods.some((entry) => entry.method === 'setImage')).toBe(false);
  });

  it('cleans up editor listeners on unmount and tolerates unmounted fileInputRef', async () => {
    const mockEditor = createMockEditor();
    const { unmount } = render(
      <SlashCommandMenu
        editor={mockEditor as unknown as Editor}
        onImageUpload={mockOnImageUpload}
      />
    );

    let resolveUpload: (url: string | null) => void = () => {};
    mockOnImageUpload.mockImplementationOnce(
      () =>
        new Promise<string | null>((resolve) => {
          resolveUpload = resolve;
        })
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(['pixels'], 'photo.png', { type: 'image/png' });
    Object.defineProperty(fileInput, 'files', { value: [file], writable: true });
    fireEvent.change(fileInput);

    unmount();
    expect(mockEditor.off).toHaveBeenCalledWith('update', expect.any(Function));
    expect(mockEditor.off).toHaveBeenCalledWith('selectionUpdate', expect.any(Function));

    await act(async () => {
      resolveUpload('/media/late.jpg');
    });
  });
});
