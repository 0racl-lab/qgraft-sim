/* dc-lite.js: tiny runtime for the QGraft static pages.
   Renders the page template with {{ path }} values from Component.renderVals(),
   expands <template data-sc="for|if"> blocks, wires on* handlers, re-renders on setState. */
(function () {
  class DCLogic {
    constructor() { this.state = {}; }
    setState(patch) { this.state = Object.assign({}, this.state, patch); render(); }
  }
  window.DCLogic = DCLogic;
  let comp, tpl, root;
  const EV = { onclick: 'click', onmouseenter: 'mouseenter', onfocus: 'focus', onsubmit: 'submit', onchange: 'change', oninput: 'input' };
  const RX = /\{\{\s*([^}]+?)\s*\}\}/g;
  function get(path, scope) {
    if (path === 'true') return true;
    if (path === 'false') return false;
    if (/^-?\d+(\.\d+)?$/.test(path)) return Number(path);
    return path.split('.').reduce((o, k) => (o == null ? undefined : o[k]), scope);
  }
  function interp(str, scope) {
    const whole = str.match(/^\s*\{\{\s*([^}]+?)\s*\}\}\s*$/);
    if (whole) return get(whole[1], scope);
    return str.replace(RX, (_, p) => { const v = get(p, scope); return v == null ? '' : String(v); });
  }
  function walk(node, scope) {
    if (node.nodeType === 3) {
      if (node.nodeValue.indexOf('{{') >= 0) node.nodeValue = node.nodeValue.replace(RX, (_, p) => { const v = get(p, scope); return v == null ? '' : String(v); });
      return;
    }
    if (node.nodeType !== 1) return;
    if (node.tagName === 'TEMPLATE' && node.dataset.sc) {
      const frag = document.createDocumentFragment();
      if (node.dataset.sc === 'for') {
        const list = get(node.getAttribute('list').replace(/[{}\s]/g, ''), scope) || [];
        const as = node.getAttribute('as');
        list.forEach(item => {
          const c = node.content.cloneNode(true);
          const s = Object.assign({}, scope, { [as]: item });
          Array.from(c.childNodes).forEach(ch => walk(ch, s));
          frag.appendChild(c);
        });
      } else if (get(node.getAttribute('value').replace(/[{}\s]/g, ''), scope)) {
        const c = node.content.cloneNode(true);
        Array.from(c.childNodes).forEach(ch => walk(ch, scope));
        frag.appendChild(c);
      }
      node.replaceWith(frag);
      return;
    }
    Array.from(node.attributes).forEach(a => {
      const n = a.name.toLowerCase();
      if (n.startsWith('hint-')) { node.removeAttribute(a.name); return; }
      if (a.value.indexOf('{{') < 0) return;
      if (EV[n]) {
        const fn = interp(a.value, scope);
        node.removeAttribute(a.name);
        if (typeof fn === 'function') node.addEventListener(EV[n], fn);
        return;
      }
      const v = interp(a.value, scope);
      if (v === false || v == null) node.removeAttribute(a.name);
      else node.setAttribute(a.name, v === true ? '' : String(v));
    });
    Array.from(node.childNodes).forEach(ch => walk(ch, scope));
  }
  function render() {
    const keep = {};
    root.querySelectorAll('input[id],textarea[id],select[id]').forEach(el => {
      keep[el.id] = el.type === 'checkbox' ? el.checked : el.value;
    });
    const focused = document.activeElement && document.activeElement.id;
    const vals = comp.renderVals() || {};
    const c = tpl.content.cloneNode(true);
    Array.from(c.childNodes).forEach(ch => walk(ch, vals));
    root.replaceChildren(c);
    Object.keys(keep).forEach(id => {
      const el = document.getElementById(id);
      if (!el) return;
      if (el.type === 'checkbox') el.checked = keep[id]; else el.value = keep[id];
    });
    if (focused) { const f = document.getElementById(focused); if (f) f.focus(); }
  }
  window.dcStart = function (Component) {
    tpl = document.getElementById('dc-tpl');
    root = document.getElementById('dc-root');
    comp = new Component();
    comp.state = comp.state || {};
    render();
  };
})();
