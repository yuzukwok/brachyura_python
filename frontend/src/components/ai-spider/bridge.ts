/**
 * JavaScript bridge injected into the preview iframe for interactive element marking.
 * Communicates with the parent frame via postMessage.
 *
 * Incoming messages (from parent, source: 'brachyura-host'):
 *   setMode   { mode: 'select' | 'drag' }
 *   highlight { selector: string }
 *   clearHighlights {}
 *   queryCount { selector: string }
 *
 * Outgoing messages (to parent, source: 'brachyura-bridge'):
 *   ready      {}
 *   hover      { selector: string }
 *   select     { selector: string, sampleText: string, similar: { selector, count } | null }
 *   matchCount { selector: string, count: number }
 *   dragSelect { selector: string, count: number }
 */

export const BRIDGE_SCRIPT = `
(function() {
  'use strict';

  var mode = 'select';
  var hoveredEl = null;
  var highlightedEls = [];

  /* ── helpers ── */

  function send(type, data) {
    window.parent.postMessage(
      Object.assign({ source: 'brachyura-bridge', type: type }, data || {}),
      '*'
    );
  }

  function buildSelector(el) {
    if (!el || el === document.body || el === document.documentElement) return 'body';
    if (el.id) return '#' + CSS.escape(el.id);

    var classes = Array.from(el.classList).filter(function(c) {
      return c.indexOf('__br_') !== 0;
    });

    if (classes.length) {
      var sel = el.tagName.toLowerCase() + '.' + classes.map(CSS.escape).join('.');
      try {
        if (document.querySelectorAll(sel).length === 1) return sel;
      } catch(e) {}
    }

    var parts = [];
    var cur = el;
    var depth = 0;
    while (cur && cur !== document.body && depth < 5) {
      var part = cur.tagName.toLowerCase();
      if (cur.id) {
        parts.unshift('#' + CSS.escape(cur.id));
        break;
      }
      var cls = Array.from(cur.classList).filter(function(c) {
        return c.indexOf('__br_') !== 0;
      });
      if (cls.length) part += '.' + cls.map(CSS.escape).join('.');
      parts.unshift(part);
      cur = cur.parentElement;
      depth++;
    }
    return parts.join(' > ');
  }

  function countMatches(selector) {
    try { return document.querySelectorAll(selector).length; }
    catch(e) { return 0; }
  }

  function findSimilar(el) {
    var tag = el.tagName.toLowerCase();
    var classes = Array.from(el.classList).filter(function(c) {
      return c.indexOf('__br_') !== 0;
    });

    if (classes.length) {
      var sel = tag + '.' + classes.map(CSS.escape).join('.');
      try {
        var n = document.querySelectorAll(sel).length;
        if (n > 1) return { selector: sel, count: n };
      } catch(e) {}
    }

    var parent = el.parentElement;
    if (parent) {
      var siblings = Array.from(parent.children).filter(function(c) {
        return c.tagName === el.tagName;
      });
      if (siblings.length > 1) {
        var pSel = buildSelector(parent);
        var childSel = pSel + ' > ' + tag;
        if (classes.length) childSel += '.' + classes.map(CSS.escape).join('.');
        return { selector: childSel, count: siblings.length };
      }
    }
    return null;
  }

  /* ── highlighting ── */

  function clearHighlights() {
    highlightedEls.forEach(function(el) {
      el.style.outline = '';
      el.style.outlineOffset = '';
      el.removeAttribute('data-br-hl');
    });
    highlightedEls = [];
  }

  function highlightSelector(selector) {
    clearHighlights();
    try {
      var els = document.querySelectorAll(selector);
      els.forEach(function(el) {
        el.style.outline = '2px solid #e6a23c';
        el.style.outlineOffset = '-1px';
        el.setAttribute('data-br-hl', '1');
      });
      highlightedEls = Array.from(els);
    } catch(e) {}
  }

  /* ── hover ── */

  document.addEventListener('mouseover', function(e) {
    var target = e.target;
    if (!target || target === document.body || target === document.documentElement) return;
    if (hoveredEl && !hoveredEl.getAttribute('data-br-hl')) {
      hoveredEl.style.outline = '';
      hoveredEl.style.outlineOffset = '';
    }
    target.style.outline = '2px solid #409eff';
    target.style.outlineOffset = '-1px';
    hoveredEl = target;
    send('hover', { selector: buildSelector(target) });
  }, false);

  document.addEventListener('mouseout', function(e) {
    var target = e.target;
    if (target && !target.getAttribute('data-br-hl')) {
      target.style.outline = '';
      target.style.outlineOffset = '';
    }
  }, false);

  /* ── click ── */

  document.addEventListener('click', function(e) {
    e.preventDefault();
    e.stopPropagation();
    var target = e.target;
    if (!target || target === document.body || target === document.documentElement) return;

    // Detect if clicked element or any ancestor is a link
    var linkEl = target.closest ? target.closest('a') : null;
    var href = null;
    var isLink = false;
    if (linkEl) {
      href = linkEl.getAttribute('href') || null;
      isLink = true;
      // Prefer the <a> element itself for the selector (cleaner than a child text span)
      if (target !== linkEl && target.childElementCount === 0 && !target.id && !target.classList.length) {
        target = linkEl;
      }
    }

    var selector = buildSelector(target);
    var sampleText = (target.textContent || '').trim().slice(0, 100);
    var similar = findSimilar(target);
    send('select', { selector: selector, sampleText: sampleText, similar: similar, href: href, isLink: isLink });
  }, true);

  /* ── prevent navigation ── */

  document.addEventListener('click', function(e) {
    var a = e.target.closest ? e.target.closest('a') : null;
    if (a) e.preventDefault();
  }, true);

  /* ── drag-select (rectangle selection) ── */

  var dragOverlay = null;
  var dragStart = null;

  function createOverlay() {
    if (dragOverlay) return;
    dragOverlay = document.createElement('div');
    dragOverlay.style.cssText =
      'position:fixed;border:2px dashed #409eff;background:rgba(64,158,255,0.08);' +
      'pointer-events:none;z-index:999999;display:none;';
    document.body.appendChild(dragOverlay);
  }

  document.addEventListener('mousedown', function(e) {
    if (mode !== 'drag') return;
    e.preventDefault();
    createOverlay();
    dragStart = { x: e.clientX, y: e.clientY };
    dragOverlay.style.display = 'block';
    dragOverlay.style.left = e.clientX + 'px';
    dragOverlay.style.top = e.clientY + 'px';
    dragOverlay.style.width = '0';
    dragOverlay.style.height = '0';
  }, false);

  document.addEventListener('mousemove', function(e) {
    if (mode !== 'drag' || !dragStart) return;
    var x = Math.min(dragStart.x, e.clientX);
    var y = Math.min(dragStart.y, e.clientY);
    var w = Math.abs(e.clientX - dragStart.x);
    var h = Math.abs(e.clientY - dragStart.y);
    dragOverlay.style.left = x + 'px';
    dragOverlay.style.top = y + 'px';
    dragOverlay.style.width = w + 'px';
    dragOverlay.style.height = h + 'px';
  }, false);

  document.addEventListener('mouseup', function(e) {
    if (mode !== 'drag' || !dragStart) return;
    var rect = {
      left: Math.min(dragStart.x, e.clientX),
      top: Math.min(dragStart.y, e.clientY),
      right: Math.max(dragStart.x, e.clientX),
      bottom: Math.max(dragStart.y, e.clientY)
    };
    dragStart = null;
    if (dragOverlay) dragOverlay.style.display = 'none';

    if (rect.right - rect.left < 5 || rect.bottom - rect.top < 5) return;

    var all = document.body.querySelectorAll('*');
    var inside = [];
    all.forEach(function(el) {
      var r = el.getBoundingClientRect();
      if (r.left >= rect.left && r.top >= rect.top &&
          r.right <= rect.right && r.bottom <= rect.bottom &&
          el.children.length === 0) {
        inside.push(el);
      }
    });

    if (!inside.length) return;

    var tags = {};
    inside.forEach(function(el) {
      var cls = Array.from(el.classList).filter(function(c) { return c.indexOf('__br_') !== 0; });
      var key = el.tagName + (cls.length ? '.' + cls.join('.') : '');
      tags[key] = (tags[key] || 0) + 1;
    });

    var bestKey = Object.keys(tags).sort(function(a, b) { return tags[b] - tags[a]; })[0];
    var sel = bestKey.toLowerCase();
    var count = countMatches(sel);
    highlightSelector(sel);
    send('dragSelect', { selector: sel, count: count });
  }, false);

  /* ── messages from parent ── */

  window.addEventListener('message', function(e) {
    var d = e.data;
    if (!d || d.source !== 'brachyura-host') return;
    switch (d.type) {
      case 'setMode':
        mode = d.mode || 'select';
        break;
      case 'highlight':
        if (d.selector) {
          highlightSelector(d.selector);
          send('matchCount', { selector: d.selector, count: countMatches(d.selector) });
        }
        break;
      case 'clearHighlights':
        clearHighlights();
        break;
      case 'queryCount':
        if (d.selector) {
          send('matchCount', { selector: d.selector, count: countMatches(d.selector) });
        }
        break;
      case 'getLinks':
        if (d.selector) {
          try {
            var linkEls = document.querySelectorAll(d.selector);
            var hrefs = [];
            linkEls.forEach(function(el) {
              var a = el.tagName === 'A' ? el : (el.querySelector ? el.querySelector('a') : null);
              if (a) {
                var h = a.getAttribute('href');
                if (h) hrefs.push(h);
              }
            });
            send('links', { selector: d.selector, hrefs: hrefs });
          } catch(ex) {}
        }
        break;
    }
  }, false);

  /* ── inject global styles ── */

  var style = document.createElement('style');
  style.textContent =
    '* { cursor: crosshair !important; }' +
    'a { pointer-events: auto !important; }';
  document.head.appendChild(style);

  send('ready', {});
})();
`
