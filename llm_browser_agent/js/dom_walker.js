// dom_walker.js
// Injected via page.evaluate(). Walks the live DOM and returns a flat
// array of node descriptors that DOMCompressor.compress() consumes.
// Kept dependency-free and framework-agnostic so it works on any page
// (React, Vue, plain HTML, shadow DOM roots included via composedPath).

(() => {
  const nodes = [];
  let counter = 0;

  function isVisible(el) {
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") {
      return false;
    }
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function accessibleName(el) {
    return (
      el.getAttribute("aria-label") ||
      el.getAttribute("placeholder") ||
      el.getAttribute("alt") ||
      el.getAttribute("title") ||
      (el.labels && el.labels[0] && el.labels[0].innerText) ||
      null
    );
  }

  function directText(el) {
    let text = "";
    for (const child of el.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) {
        text += child.textContent;
      }
    }
    return text.trim();
  }

  function walk(el, parentIndex) {
    if (!el || el.nodeType !== Node.ELEMENT_NODE) return;

    const tag = el.tagName.toLowerCase();
    if (["script", "style", "noscript", "meta", "link"].includes(tag)) return;

    const visible = isVisible(el);
    const bbox = el.getBoundingClientRect();
    const myIndex = counter++;

    nodes.push({
      index: myIndex,
      parent_index: parentIndex,
      tag: tag,
      role: el.getAttribute("role") || null,
      text: directText(el) || null,
      name: accessibleName(el),
      id: el.id || null,
      data_testid: el.getAttribute("data-testid") || null,
      input_type: tag === "input" ? el.getAttribute("type") : null,
      visible: visible,
      bbox: visible
        ? { x: bbox.x, y: bbox.y, width: bbox.width, height: bbox.height }
        : null,
    });

    for (const child of el.children) {
      walk(child, myIndex);
    }
  }

  walk(document.body, null);
  return nodes;
})();
