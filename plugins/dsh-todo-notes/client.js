window.__ModuleLoader__.load({
  id: 'dsh-todo-notes',
  factory(require) {
    const React = require('react');
    const h = React.createElement;
    const { useCallback, useEffect, useRef, useState } = React;

    /** Client locale namespace for every visible string. */
    const NS = 'todo-notes';
    /** Same-origin route registered by this bundle's Host half. */
    const API = '/plugin/todo-notes/data';
    /** The Host accepts up to 1 MiB, so the client keeps its document under that. */
    const MAX_ITEMS = 500;
    const MAX_BYTES = 900 * 1024;

    const en = {
      panel: 'Todo notes',
      title: 'Todo notes',
      subtitle: 'Saved on this machine, so the list survives a restart.',
      'add.label': 'New todo',
      'add.placeholder': 'Add a todo and press Enter',
      'add.button': 'Add',
      'filter.group': 'Filter todos',
      'filter.all': 'All',
      'filter.open': 'Open',
      'filter.done': 'Done',
      empty: 'No todos yet. Add one above.',
      'empty.filtered': 'Nothing matches this filter.',
      remaining: '{n} open',
      'clear.done': 'Clear completed',
      'save.saving': 'Saving…',
      'save.saved': 'Saved',
      'save.error': 'Not saved: the Host could not write the notes file.',
      'load.error': 'Could not load the notes.',
      retry: 'Retry',
      undo: 'Undo',
      'undo.deleted': 'Deleted one todo.',
      'undo.cleared': 'Cleared {n} completed todos.',
      'delete.label': 'Delete {text}',
      'toggle.done': 'Mark {text} as done',
      'toggle.open': 'Mark {text} as open',
      'storage.note': 'Stored in ~/.dsh/todo-notes/notes.json',
      loading: 'Loading…',
      'limit.items': 'This notepad holds at most {n} todos. Delete some before adding more.',
      'limit.size': 'The notes are too large to save. Delete some long todos first.',
    };

    const zh = {
      panel: '待办记事本',
      title: '待办记事本',
      subtitle: '保存在本机，重启后仍然存在。',
      'add.label': '新待办',
      'add.placeholder': '输入待办，按回车添加',
      'add.button': '添加',
      'filter.group': '筛选待办',
      'filter.all': '全部',
      'filter.open': '未完成',
      'filter.done': '已完成',
      empty: '还没有待办，先在上方添加一条。',
      'empty.filtered': '没有符合筛选条件的待办。',
      remaining: '{n} 项未完成',
      'clear.done': '清除已完成',
      'save.saving': '保存中…',
      'save.saved': '已保存',
      'save.error': '未保存：Host 写入记事文件失败。',
      'load.error': '无法读取记事。',
      retry: '重试',
      undo: '撤销',
      'undo.deleted': '已删除一条待办。',
      'undo.cleared': '已清除 {n} 条已完成待办。',
      'delete.label': '删除{text}',
      'toggle.done': '标记{text}为已完成',
      'toggle.open': '标记{text}为未完成',
      'storage.note': '保存在 ~/.dsh/todo-notes/notes.json',
      loading: '加载中…',
      'limit.items': '记事本最多保存 {n} 条待办，请先删除一些。',
      'limit.size': '记事内容过长，无法保存，请先删除一些长待办。',
    };

    const CSS = `
.tdn-root {
  box-sizing: border-box;
  height: 100%;
  overflow-y: auto;
  padding: 28px clamp(20px, 4vw, 40px) 48px;
  background: var(--dsw-alias-bg-base);
  color: var(--dsw-alias-label-primary);
  font-size: 14px;
  line-height: 1.6;
}
.tdn-inner { max-width: 720px; margin: 0 auto; }
.tdn-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.tdn-title { margin: 0; font-size: 20px; font-weight: 500; letter-spacing: -0.01em; }
.tdn-sub { margin: 4px 0 0; color: var(--dsw-alias-label-secondary); font-size: 12px; }
.tdn-count {
  flex: none; margin-top: 2px; padding: 3px 10px; border-radius: 999px;
  background: var(--dsw-alias-bg-layer-2); color: var(--dsw-alias-label-secondary); font-size: 12px;
}
.tdn-add { display: flex; gap: 8px; margin: 24px 0 14px; }
.tdn-input {
  box-sizing: border-box; flex: 1; min-width: 0; height: 36px; padding: 0 12px;
  border: 1px solid var(--dsw-alias-border-l1); border-radius: 8px;
  background: var(--dsw-alias-bg-layer-1); color: var(--dsw-alias-label-primary);
  font: inherit; outline: none;
}
.tdn-input::placeholder { color: var(--dsw-alias-label-secondary); }
.tdn-input:focus-visible { border-color: var(--dsw-alias-brand-primary); box-shadow: 0 0 0 2px color-mix(in srgb, var(--dsw-alias-brand-primary) 24%, transparent); }
.tdn-addbtn {
  flex: none; height: 36px; padding: 0 16px; border: 0; border-radius: 8px;
  background: var(--dsw-alias-brand-primary); color: #fff; font: inherit; font-weight: 500; cursor: pointer;
}
.tdn-addbtn:disabled { opacity: 0.45; cursor: default; }
.tdn-addbtn:focus-visible, .tdn-ghost:focus-visible, .tdn-remove:focus-visible, .tdn-filter:focus-visible {
  outline: 2px solid var(--dsw-alias-brand-primary); outline-offset: 2px;
}
.tdn-filters { display: flex; gap: 6px; margin-bottom: 12px; }
.tdn-filter {
  height: 26px; padding: 0 10px; border: 1px solid transparent; border-radius: 999px;
  background: transparent; color: var(--dsw-alias-label-secondary); font: inherit; font-size: 12px; cursor: pointer;
}
.tdn-filter:hover { background: var(--dsw-alias-bg-layer-2); }
.tdn-filter[aria-pressed='true'] {
  background: var(--dsw-alias-bg-layer-1); border-color: var(--dsw-alias-border-l1); color: var(--dsw-alias-label-primary);
}
.tdn-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.tdn-item {
  display: flex; align-items: flex-start; gap: 10px;
  padding: 10px 10px 10px 12px; border: 1px solid var(--dsw-alias-border-l1); border-radius: 10px;
  background: var(--dsw-alias-bg-layer-1);
}
.tdn-checkbox {
  flex: none; width: 16px; height: 16px; margin: 3px 0 0; cursor: pointer;
  accent-color: var(--dsw-alias-brand-primary);
}
.tdn-text { flex: 1; min-width: 0; overflow-wrap: anywhere; white-space: pre-wrap; }
.tdn-item-done .tdn-text { color: var(--dsw-alias-label-secondary); text-decoration: line-through; }
.tdn-remove {
  flex: none; display: grid; place-items: center; width: 26px; height: 26px; margin: -2px -2px 0 0;
  border: 0; border-radius: 6px; background: transparent; color: var(--dsw-alias-label-secondary); cursor: pointer;
  opacity: 0.45; transition: opacity 120ms ease;
}
.tdn-item:hover .tdn-remove, .tdn-remove:focus-visible { opacity: 1; }
.tdn-remove:hover { background: var(--dsw-alias-bg-layer-2); color: var(--dsw-alias-label-primary); }
.tdn-empty {
  padding: 32px 16px; border: 1px dashed var(--dsw-alias-border-l1); border-radius: 10px;
  color: var(--dsw-alias-label-secondary); text-align: center;
}
.tdn-error {
  margin: 12px 0 0; padding: 10px 12px; border: 1px solid var(--dsw-alias-state-error-primary); border-radius: 8px;
  color: var(--dsw-alias-state-error-primary); font-size: 12px;
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
}
.tdn-undo {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  margin: 12px 0 0; padding: 8px 12px; border-radius: 8px;
  background: var(--dsw-alias-bg-layer-2); color: var(--dsw-alias-label-primary); font-size: 12px;
}
.tdn-foot {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px;
  margin-top: 18px; padding-top: 12px; border-top: 1px solid var(--dsw-alias-border-l1);
  color: var(--dsw-alias-label-secondary); font-size: 12px;
}
.tdn-ghost {
  height: 26px; padding: 0 10px; border: 0; border-radius: 6px; background: transparent;
  color: var(--dsw-alias-label-secondary); font: inherit; font-size: 12px; cursor: pointer;
}
.tdn-ghost:hover:not(:disabled) { background: var(--dsw-alias-bg-layer-2); color: var(--dsw-alias-label-primary); }
.tdn-ghost:disabled { opacity: 0.45; cursor: default; }
.tdn-save[data-state='saved'] { color: var(--dsw-alias-state-success-primary); }
`;

    /** Decorative checklist glyph for the sidebar panel row. */
    function TodoIcon({ size }) {
      return h('svg', {
        viewBox: '0 0 24 24', width: size, height: size, fill: 'none', stroke: 'currentColor',
        strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true,
      },
      h('rect', { x: 3.5, y: 4.5, width: 17, height: 15, rx: 3 }),
      h('path', { d: 'M7.6 12.3l2.9 2.9 5.9-6' }));
    }

    /** Small × glyph for the row delete button. */
    function CloseGlyph() {
      return h('svg', {
        viewBox: '0 0 16 16', width: 14, height: 14, fill: 'none', stroke: 'currentColor',
        strokeWidth: 1.6, strokeLinecap: 'round', 'aria-hidden': true,
      }, h('path', { d: 'M4 4l8 8M12 4l-8 8' }));
    }

    /** Keep an accessible label short for long todo text. */
    function labelText(text) {
      return text.length > 80 ? `${text.slice(0, 80)}…` : text;
    }

    let nextId = 0;
    /** Make one item id that stays unique per client. */
    function makeId() {
      nextId += 1;
      return `todo-${Date.now().toString(36)}-${nextId.toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
    }

    /** Read the document from the Host route. */
    async function loadDocument() {
      const response = await fetch(API, { headers: { accept: 'application/json' } });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const document = await response.json();
      return Array.isArray(document.items) ? document.items : [];
    }

    /** Replace the stored document. */
    async function saveDocument(items) {
      const response = await fetch(API, {
        method: 'PUT',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ items }),
        keepalive: true,
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
    }

    /**
     * Render the todo notepad page.
     * @param props - slot props with the localized translate function.
     * @returns the notepad element tree.
     */
    function TodoPage(props) {
      const t = props.t;
      const [items, setItems] = useState(null);
      const [draft, setDraft] = useState('');
      const [filter, setFilter] = useState('all');
      const [loadFailed, setLoadFailed] = useState(false);
      const [saveState, setSaveState] = useState('idle');
      const [undo, setUndo] = useState(null);
      const [limitError, setLimitError] = useState(null);
      const sequence = useRef(0);
      const pending = useRef(null);
      const saving = useRef(false);

      const load = useCallback(() => {
        setLoadFailed(false);
        setItems(null);
        loadDocument()
          .then(next => setItems(next))
          .catch(() => setLoadFailed(true));
      }, []);

      useEffect(() => { load(); }, [load]);

      // An undo offer expires on its own; a newer edit retires it as well.
      useEffect(() => {
        if (undo === null) return undefined;
        const timer = window.setTimeout(() => setUndo(null), 8000);
        return () => window.clearTimeout(timer);
      }, [undo]);

      /** Send the newest snapshot once the previous write settles, so saves land in order. */
      const flush = useCallback(function flush() {
        if (saving.current) return;
        const next = pending.current;
        if (next === null) return;
        pending.current = null;
        saving.current = true;
        const mine = sequence.current + 1;
        sequence.current = mine;
        setSaveState('saving');
        saveDocument(next)
          .then(() => { if (sequence.current === mine) setSaveState('saved'); })
          .catch(() => { if (sequence.current === mine) setSaveState('error'); })
          .finally(() => { saving.current = false; flush(); });
      }, []);

      const commit = useCallback((next, options) => {
        if (options === undefined || options.keepUndo !== true) setUndo(null);
        setLimitError(null);
        setItems(next);
        pending.current = next;
        flush();
      }, [flush]);

      const add = () => {
        const text = draft.trim();
        if (text === '' || items === null) return;
        if (items.length >= MAX_ITEMS) {
          setLimitError('limit.items');
          return;
        }
        const next = items.concat([{ id: makeId(), text: text.slice(0, 4000), done: false, createdAt: Date.now() }]);
        if (JSON.stringify({ items: next }).length > MAX_BYTES) {
          setLimitError('limit.size');
          return;
        }
        setDraft('');
        commit(next);
      };

      const toggle = (id) => {
        if (items === null) return;
        commit(items.map(item => (item.id === id ? { ...item, done: !item.done } : item)));
      };

      const remove = (id) => {
        if (items === null) return;
        const previous = items;
        commit(previous.filter(item => item.id !== id));
        setUndo({ items: previous, message: t('undo.deleted') });
      };

      const clearDone = () => {
        if (items === null) return;
        const done = items.filter(item => item.done);
        if (done.length === 0) return;
        const previous = items;
        commit(previous.filter(item => !item.done));
        setUndo({ items: previous, message: t('undo.cleared', { n: done.length }) });
      };

      const retrySave = () => {
        if (items === null) return;
        pending.current = items;
        flush();
      };

      const restore = () => {
        if (undo === null) return;
        const restored = undo.items;
        setUndo(null);
        commit(restored, { keepUndo: true });
      };

      const doneCount = items === null ? 0 : items.filter(item => item.done).length;
      const openCount = items === null ? 0 : items.length - doneCount;
      const visible = items === null ? [] : items.filter(item => (
        filter === 'all' ? true : filter === 'done' ? item.done : !item.done
      ));

      const saveLabel = saveState === 'saving' ? t('save.saving')
        : saveState === 'saved' ? t('save.saved') : '';

      const filterButton = (value, label) => h('button', {
        key: value,
        type: 'button',
        className: 'tdn-filter',
        'aria-pressed': filter === value ? 'true' : 'false',
        onClick: () => setFilter(value),
      }, label);

      const rows = visible.map((item) => {
        const checkbox = h('input', {
          type: 'checkbox',
          className: 'tdn-checkbox',
          checked: item.done,
          'aria-label': item.done
            ? t('toggle.open', { text: labelText(item.text) })
            : t('toggle.done', { text: labelText(item.text) }),
          onChange: () => toggle(item.id),
        });
        const text = h('span', { className: 'tdn-text' }, item.text);
        const removeButton = h('button', {
          type: 'button',
          className: 'tdn-remove',
          'aria-label': t('delete.label', { text: labelText(item.text) }),
          onClick: () => remove(item.id),
        }, h(CloseGlyph));
        return h('li', {
          key: item.id,
          className: item.done ? 'tdn-item tdn-item-done' : 'tdn-item',
        }, checkbox, text, removeButton);
      });

      let body = null;
      if (items === null && !loadFailed) {
        body = h('div', { className: 'tdn-empty' }, t('loading'));
      } else if (loadFailed) {
        body = h('div', { className: 'tdn-error', role: 'alert' },
          h('span', null, t('load.error')),
          h('button', { type: 'button', className: 'tdn-ghost', onClick: load }, t('retry')));
      } else if (visible.length === 0) {
        body = h('div', { className: 'tdn-empty' }, items.length === 0 ? t('empty') : t('empty.filtered'));
      } else {
        body = h('ul', { className: 'tdn-list' }, rows);
      }

      const header = h('header', { className: 'tdn-head' },
        h('div', null,
          h('h1', { className: 'tdn-title' }, t('title')),
          h('p', { className: 'tdn-sub' }, t('subtitle'))),
        h('span', { className: 'tdn-count' }, items === null ? '—' : t('remaining', { n: openCount })));

      const form = h('form', {
        className: 'tdn-add',
        onSubmit: (event) => { event.preventDefault(); add(); },
      },
      h('input', {
        className: 'tdn-input',
        type: 'text',
        value: draft,
        maxLength: 4000,
        placeholder: t('add.placeholder'),
        'aria-label': t('add.label'),
        onChange: event => setDraft(event.target.value),
      }),
      h('button', {
        type: 'submit',
        className: 'tdn-addbtn',
        disabled: draft.trim() === '' || items === null,
      }, t('add.button')));

      const filters = h('div', { className: 'tdn-filters', role: 'group', 'aria-label': t('filter.group') },
        filterButton('all', t('filter.all')),
        filterButton('open', t('filter.open')),
        filterButton('done', t('filter.done')));

      const saveError = saveState === 'error' ? h('div', { className: 'tdn-error', role: 'alert' },
        h('span', null, t('save.error')),
        h('button', { type: 'button', className: 'tdn-ghost', onClick: retrySave }, t('retry'))) : null;

      const undoBar = undo === null ? null : h('div', { className: 'tdn-undo', role: 'status' },
        h('span', null, undo.message),
        h('button', { type: 'button', className: 'tdn-ghost', onClick: restore }, t('undo')));

      const limitBanner = limitError === null ? null : h('div', { className: 'tdn-error', role: 'alert' },
        h('span', null, t(limitError, { n: MAX_ITEMS })));

      const footer = h('footer', { className: 'tdn-foot' },
        h('div', { style: { display: 'flex', alignItems: 'center', gap: '8px' } },
          h('button', {
            type: 'button',
            className: 'tdn-ghost',
            disabled: items === null || doneCount === 0,
            onClick: clearDone,
          }, t('clear.done')),
          h('span', {
            'aria-live': 'polite',
            className: 'tdn-save',
            'data-state': saveState,
          }, saveLabel)),
        h('span', { title: t('storage.note'), style: { whiteSpace: 'nowrap' } }, t('storage.note')));

      return h('div', { className: 'tdn-root' },
        h('style', null, CSS),
        h('div', { className: 'tdn-inner' }, header, form, filters, body, saveError, limitBanner, undoBar, footer));
    }

    return {
      inject: ['slots', 'locale'],
      apply(ctx) {
        ctx.effect(() => ctx.locale.register(NS, { en, zh }), 'todo-notes: dictionaries');
        const t = ctx.locale.bind(NS);
        ctx.slots.inject('main', () => ctx.slots.register({
          name: 'main',
          key: 'todo',
          locale: NS,
        }, TodoPage));
        ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({
          name: 'sidebar.panellist',
          id: 'todo',
          order: 15,
          locale: NS,
          label: () => t('panel'),
        }, TodoIcon));
      },
    };
  },
});
