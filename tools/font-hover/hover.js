(() => {
  if (globalThis.babelingFontHover || window !== window.top || !['http:', 'https:'].includes(location.protocol)
      || !['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)) return;

  const tooltip = document.createElement('div');
  tooltip.style.cssText = `
    all: initial !important; position: fixed !important;
    z-index: 2147483647 !important; pointer-events: none !important;
    padding: 4px 8px !important; border-radius: 4px !important;
    color: white !important; background: #202124 !important;
    font: 12px/1.4 system-ui !important; max-width: calc(100vw - 24px) !important;
  `;
  let point;
  let active = false;

  const state = globalThis.babelingFontHover = {
    request: 0,
    target: null,
    show(request, families) {
      if (request !== state.request || !active || families.length === 0) return;
      tooltip.textContent = families.join(' · ');
      document.documentElement.append(tooltip);
      positionTooltip();
    },
  };

  function positionTooltip() {
    if (!tooltip.isConnected) return;
    const maxLeft = innerWidth - tooltip.offsetWidth - 6;
    const below = point.y + 18;
    const top = below + tooltip.offsetHeight <= innerHeight
      ? below : point.y - tooltip.offsetHeight - 10;
    tooltip.style.setProperty('left', `${Math.max(6, Math.min(point.x + 12, maxLeft))}px`, 'important');
    tooltip.style.setProperty('top', `${Math.max(6, top)}px`, 'important');
  }

  function textAtPointer() {
    const caret = document.caretPositionFromPoint(point.x, point.y);
    const text = caret?.offsetNode;
    if (text?.nodeType !== Node.TEXT_NODE || !text.data.trim()) return null;

    // The caret API can return the nearest text even while the pointer is over blank space.
    const range = document.createRange();
    range.selectNodeContents(text);
    for (const rect of range.getClientRects()) {
      if (point.x >= rect.left && point.x <= rect.right
          && point.y >= rect.top && point.y <= rect.bottom) return text.parentElement;
    }
    return null;
  }

  function refresh() {
    const target = active && point ? textAtPointer() : null;
    if (target === state.target) {
      positionTooltip();
      return;
    }
    tooltip.remove();
    state.target = target;
    state.request += 1;
    if (target) globalThis.babelingRequestFonts(String(state.request));
  }

  function updateModifiers(event) {
    active = event.altKey && !event.shiftKey && !event.ctrlKey && !event.metaKey;
    refresh();
  }

  function leave() {
    point = undefined;
    refresh();
  }

  window.addEventListener('pointermove', event => {
    point = { x: event.clientX, y: event.clientY };
    updateModifiers(event);
  }, { capture: true, passive: true });
  window.addEventListener('pointerout', event => {
    if (!event.relatedTarget) leave();
  }, true);
  window.addEventListener('keydown', updateModifiers, true);
  window.addEventListener('keyup', updateModifiers, true);
  window.addEventListener('blur', leave);
  window.addEventListener('scroll', refresh, { capture: true, passive: true });
  document.fonts.addEventListener('loadingdone', () => {
    if (!state.target) return;
    state.target = null;
    refresh();
  });
})();
