/* A labelled glass picker; the hidden select retains the existing chat workflow. */
window.createConversationPicker = function(prefix = "") {
  const select = document.querySelector(`#${prefix}conversation-picker`);
  const trigger = document.querySelector(`#${prefix}conversation-trigger`);
  if (!select || !trigger) return;
  const panel = document.querySelector(`#${prefix}conversation-menu`);
  const list = document.querySelector(`#${prefix}conversation-options`);
  const title = document.querySelector(`#${prefix}conversation-title`);
  const controller=new AbortController();
  const on=(target,type,handler,options={})=>target.addEventListener(type,handler,typeof options==='boolean'?{capture:options,signal:controller.signal}:{...options,signal:controller.signal});
  const native = typeof panel.showPopover === 'function';
  panel.classList.toggle('picker-fallback', !native);
  const rows = () => [...list.querySelectorAll('[role="option"]')];
  const label = value => !value || value === 'New conversation' ? 'Current chat' : value;
  function close(restoreFocus = false) {
    if (native && panel.matches(':popover-open')) panel.hidePopover();
    panel.hidden = true;
    trigger.setAttribute('aria-expanded', 'false');
    if (restoreFocus && !trigger.disabled) trigger.focus();
  }
  function sync() {
    const current = [...select.options].find(option => option.value === select.value);
    title.textContent = current ? label(current.textContent) : 'Your chats';
    trigger.setAttribute('aria-label', `Choose a saved chat: ${title.textContent}`);
    trigger.disabled = select.disabled || !select.options.length;
    if (trigger.disabled) close();
    list.replaceChildren();
    for (const option of select.options) {
      const row = document.createElement('button');
      row.type = 'button'; row.className = 'conversation-option'; row.tabIndex = -1;
      row.setAttribute('role', 'option');
      row.setAttribute('aria-selected', String(option.value === select.value));
      row.append(trigger.querySelector('.ui-icon').cloneNode(true));
      const text = document.createElement('span'); text.textContent = label(option.textContent); row.append(text);
      const check = document.createElement('span'); check.className = 'conversation-check'; check.textContent = '✓'; check.setAttribute('aria-hidden', 'true'); row.append(check);
      row.addEventListener('click', () => {
        if (select.disabled) return;
        select.value = option.value;
        close(true);
        sync();
        select.dispatchEvent(new Event('change', {bubbles:true}));
      });
      list.append(row);
    }
  }
  function position() {
    if (!native || panel.hidden) return;
    const anchor = trigger.getBoundingClientRect();
    if (anchor.bottom < 0 || anchor.top > window.innerHeight) { close(); return; }
    const viewport = document.documentElement.clientWidth;
    panel.style.width = `${Math.min(Math.max(anchor.width, 280), viewport - 24)}px`;
    const size = panel.getBoundingClientRect();
    panel.style.left = `${Math.max(12, Math.min(anchor.left, viewport - size.width - 12))}px`;
    panel.style.top = `${Math.max(12, Math.min(anchor.bottom + 8, window.innerHeight - size.height - 12))}px`;
  }
  function focusRow(row) {
    if (!row) return;
    row.focus({preventScroll:true});
    // Reveal keyboard-selected rows inside the list without scrolling the page.
    if (row.offsetTop < list.scrollTop) list.scrollTop = row.offsetTop;
    else if (row.offsetTop + row.offsetHeight > list.scrollTop + list.clientHeight)
      list.scrollTop = row.offsetTop + row.offsetHeight - list.clientHeight;
  }
  function open(last = false) {
    if (trigger.disabled) return;
    panel.hidden = false;
    if (native && !panel.matches(':popover-open')) panel.showPopover();
    position();
    trigger.setAttribute('aria-expanded', 'true');
    const options = rows();
    focusRow(last ? options.at(-1) : options.find(row => row.getAttribute('aria-selected') === 'true') || options[0]);
  }
  on(trigger,'click', () => panel.hidden ? open() : close());
  on(trigger,'keydown', event => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); open(event.key === 'ArrowUp'); }
  });
  on(list,'keydown', event => {
    const options = rows(), index = options.indexOf(document.activeElement);
    let next;
    if (event.key === 'ArrowDown') next = (index + 1) % options.length;
    if (event.key === 'ArrowUp') next = (index - 1 + options.length) % options.length;
    if (event.key === 'Home') next = 0;
    if (event.key === 'End') next = options.length - 1;
    if (next !== undefined) { event.preventDefault(); focusRow(options[next]); }
  });
  on(document,'keydown', event => {
    if (panel.hidden) return;
    if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close(true); }
    if (event.key === 'Tab') close(true);
  }, true);
  on(document,'pointerdown', event => {
    if (!panel.hidden && !panel.contains(event.target) && !trigger.contains(event.target)) close();
  });
  on(window,'resize', () => close(), {passive:true});
  on(document,'scroll', event => { if (!panel.hidden && !panel.contains(event.target)) { if(native) position(); else close(); } }, {capture:true, passive:true});
  sync();
  return {sync,close,destroy(){close();controller.abort();}};
};
window.InvestIQPages.register(()=>document.querySelector("#conversation-picker"),()=>{const picker=window.createConversationPicker();window.SIPConversationPicker=picker;return ()=>{picker.destroy();window.SIPConversationPicker=null;};});
