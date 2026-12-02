/* Short contextual help. A shared top-layer bubble avoids clipping inside glass cards. */
(() => {
  const bubble = document.querySelector('#context-tooltip') || document.createElement('div');
  bubble.id = 'context-tooltip';
  bubble.className = 'context-tooltip';
  bubble.setAttribute('role', 'tooltip');
  bubble.setAttribute('popover', 'manual');
  bubble.hidden = true;
  document.body.append(bubble);
  const nativePopover = typeof bubble.showPopover === 'function';
  let active = null, pinned = false, timer;
  const cancel = () => clearTimeout(timer);
  function hide() {
    cancel();
    active?.removeAttribute('aria-describedby');
    if (nativePopover && bubble.matches(':popover-open')) bubble.hidePopover();
    bubble.hidden = true;
    active = null;
    pinned = false;
  }
  function show(trigger) {
    cancel();
    if (active !== trigger) {
      active?.removeAttribute('aria-describedby');
      pinned = false;
    }
    active = trigger;
    bubble.textContent = trigger.dataset.help;
    trigger.setAttribute('aria-describedby', bubble.id);
    bubble.hidden = false;
    if (nativePopover && !bubble.matches(':popover-open')) bubble.showPopover();
    const anchor = trigger.getBoundingClientRect();
    const rect = bubble.getBoundingClientRect();
    const width = document.documentElement.clientWidth;
    const height = window.innerHeight;
    const above = anchor.top >= rect.height + 20;
    const left = Math.max(12, Math.min(anchor.left + anchor.width / 2 - rect.width / 2, width - rect.width - 12));
    const top = Math.max(12, Math.min(above ? anchor.top - rect.height - 9 : anchor.bottom + 9, height - rect.height - 12));
    bubble.style.left = `${left}px`;
    bubble.style.top = `${top}px`;
  }
  function scheduleHide() {
    cancel();
    timer = setTimeout(() => {
      if (!pinned && active && document.activeElement !== active && !active.matches(':hover') && !bubble.matches(':hover')) hide();
    }, 160);
  }
  const bound = new WeakSet();
  function bind() {
    for (const trigger of document.querySelectorAll('[data-help]')) {
      if (bound.has(trigger)) continue;
      bound.add(trigger);
      trigger.addEventListener('pointerenter', event => {
        if (event.pointerType !== 'touch' && (!pinned || active === trigger)) show(trigger);
      });
      trigger.addEventListener('pointerleave', scheduleHide);
      trigger.addEventListener('focus', () => show(trigger));
      trigger.addEventListener('blur', () => { if (active === trigger) { pinned = false; scheduleHide(); } });
      trigger.addEventListener('click', () => {
        if (pinned && active === trigger) hide();
        else { show(trigger); pinned = true; }
      });
    }
  }
  bind();
  document.addEventListener('turbo:load', bind);
  document.addEventListener('turbo:before-render', hide);
  bubble.addEventListener('pointerenter', cancel);
  bubble.addEventListener('pointerleave', scheduleHide);
  document.addEventListener('pointerdown', event => {
    if (active && !active.contains(event.target) && !bubble.contains(event.target)) hide();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && active) {
      hide(); event.stopPropagation();
    }
  }, true);
  window.addEventListener('resize', hide, {passive:true});
  // Scrolling the bubble itself must not close a long message.
  document.addEventListener('scroll', event => { if (event.target !== bubble) hide(); }, {capture:true, passive:true});
})();
