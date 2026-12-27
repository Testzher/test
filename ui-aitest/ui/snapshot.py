from __future__ import annotations

from typing import Any

_SNAPSHOT_JS = """
() => {
  const isVisible = (el) => {
    if (!(el instanceof Element)) return false;
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) {
      return false;
    }
    const rects = el.getClientRects();
    return rects.length > 0;
  };
  const nodes = Array.from(document.querySelectorAll(
    'input, button, a, textarea, select, [role="button"], [role="combobox"], .el-select, [contenteditable="true"]'
  )).filter(isVisible).slice(0, 80);
  const elements = nodes.map((el) => {
    const rawId = el.id || '';
    const isDynamicId = /^el-id-/i.test(rawId);
    const idSel = rawId && !isDynamicId ? `#${rawId}` : null;
    const name = el.getAttribute('name');
    const nameSel = name ? `${el.tagName.toLowerCase()}[name="${name}"]` : null;
    const placeholder = el.getAttribute('placeholder') || '';
    const aria_label = el.getAttribute('aria-label') || '';
    const text = (el.innerText || el.value || '').trim().slice(0, 80);
    // Prefer stable name selector; never expose Element Plus dynamic #el-id-*
    const selector = nameSel || idSel || null;
    return {
      selector,
      tag: el.tagName.toLowerCase(),
      type: el.getAttribute('type') || '',
      name: name || '',
      placeholder,
      aria_label,
      text,
      role: el.getAttribute('role') || '',
    };
  }).filter(e => e.selector || e.placeholder || e.aria_label || e.text);
  return {
    url: location.href,
    title: document.title,
    body_text: (document.body && document.body.innerText || '').slice(0, 2000),
    elements,
  };
}
"""


def collect_snapshot(page: Any) -> dict:
    return page.evaluate(_SNAPSHOT_JS)
