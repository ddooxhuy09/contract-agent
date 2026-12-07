import { Children, useEffect, useId, useRef, useState } from 'react';

export default function SelectField({ children, className = '', onChange, value, ...props }) {
  const options = Children.toArray(children).flatMap(child => child.type === 'option' ? [child] : Children.toArray(child.props.children));
  const uid = useId(), button = useRef(null), list = useRef(null);
  const [open, setOpen] = useState(false), [active, setActive] = useState(0);
  useEffect(() => {
    if (!open) return;
    const dismiss = event => { if (!list.current?.contains(event.target)) list.current?.hidePopover(); };
    window.addEventListener('resize', dismiss);
    window.addEventListener('scroll', dismiss, true);
    return () => { window.removeEventListener('resize', dismiss); window.removeEventListener('scroll', dismiss, true); };
  }, [open]);
  const selected = options.findIndex(option => option.props.value === value);
  const close = () => list.current.hidePopover();
  const move = index => {
    const next = Math.max(0, Math.min(options.length - 1, index));
    setActive(next);
    requestAnimationFrame(() => document.getElementById(`${uid}-${next}`)?.scrollIntoView({ block: 'nearest' }));
  };
  const show = () => {
    const rect = button.current.getBoundingClientRect();
    const below = innerHeight - rect.bottom - 12, above = rect.top - 12;
    const up = below < 180 && above > below;
    Object.assign(list.current.style, { width: `${Math.min(rect.width, innerWidth - 24)}px`, left: `${Math.max(12, Math.min(rect.left, innerWidth - rect.width - 12))}px`, top: up ? 'auto' : `${rect.bottom + 6}px`, bottom: up ? `${innerHeight - rect.top + 6}px` : 'auto', maxHeight: `${Math.max(0, Math.min(320, up ? above : below) - 6)}px` });
    list.current.showPopover();
    move(Math.max(0, selected));
  };
  const choose = index => {
    if (!options[index]) return;
    onChange({ target: { value: options[index].props.value } });
    close(); button.current.focus();
  };
  return <span className={`select-field ${className}`}>
    <button {...props} ref={button} type="button" className="select-trigger" role="combobox" aria-haspopup="listbox" aria-expanded={open} aria-controls={uid} aria-activedescendant={open ? `${uid}-${active}` : undefined}
      onClick={() => open ? close() : show()}
      onKeyDown={event => {
        if (event.key === 'Tab') { close(); return; }
        if (event.key.length === 1 && event.key !== ' ' && !event.ctrlKey && !event.metaKey && !event.altKey) {
          const start = open ? active + 1 : selected + 1;
          const index = options.findIndex((_, offset) => {
            const option = options[(start + offset) % options.length];
            return Children.toArray(option.props.children).join('').trim().toLocaleLowerCase('vi').startsWith(event.key.toLocaleLowerCase('vi'));
          });
          if (index >= 0) { if (!open) show(); move((start + index) % options.length); }
          return;
        }
        if (!['ArrowDown', 'ArrowUp', 'Home', 'End', 'Enter', ' ', 'Escape'].includes(event.key)) return;
        event.preventDefault();
        if (event.key === 'Escape') close();
        else if (!open) show();
        else if (event.key === 'Enter' || event.key === ' ') choose(active);
        else move(event.key === 'Home' ? 0 : event.key === 'End' ? options.length - 1 : active + (event.key === 'ArrowDown' ? 1 : -1));
      }}>
      <span className="select-value" title={Children.toArray(options[selected]?.props.children).join('')}>{options[selected]?.props.label || options[selected]?.props.children || 'Chọn…'}</span><span aria-hidden="true" className="material-symbols-outlined select-chevron">{open ? "expand_less" : "expand_more"}</span>
    </button>
    <div ref={list} id={uid} popover="auto" role="listbox" aria-label={props['aria-label']} className="select-menu" onToggle={event => setOpen(event.newState === 'open')}>
      {options.map((option, index) => <div key={option.props.value} id={`${uid}-${index}`} role="option" aria-selected={index === selected} className={`select-option ${active === index ? 'is-active' : ''}`} onPointerMove={() => setActive(index)} onMouseDown={event => event.preventDefault()} onClick={() => choose(index)}>
        <span className="select-option-copy">{option.props.children}</span><span aria-hidden="true" className="material-symbols-outlined select-check" aria-hidden="true">{index === selected ? 'check' : ''}</span>
      </div>)}
    </div>
  </span>;
}
