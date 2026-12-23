// dash-lite.js: a minimal stand-in for the dashboard runtime the page was first written for.
// It loads JSON datasets, works out derived values (calcs) and runs the page's drawings whenever data
// arrives or a drawn element changes width. API: dash.load, dash.data, dash.calc, dash.draw, dash.colors.
(() => {
  const sources = {};   // id -> {status, data, meta, message}
  const calcs = {};     // id -> {inputs, fn, cache: {key, value}}
  const draws = [];     // [{name, spec}]
  const mounted = new WeakMap();   // element -> {name, made}
  const widths = new WeakMap();
  let scheduled = false;

  const dash = (window.dash = {
    colors: Array.from({ length: 8 }, (_, i) => `var(--chart-${i + 1})`),

    load(id, url) {
      sources[id] = { status: 'loading', data: [] };
      fetch(url, { cache: 'no-cache' })
        .then((r) => { if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`); return r.json(); })
        .then((j) => { sources[id] = { status: 'ok', data: Array.isArray(j) ? j : j.rows || [], meta: j.meta }; schedule(); })
        .catch((e) => { console.error(e); sources[id] = { status: 'error', data: [], message: String(e) }; schedule(); });
    },

    data(id) {
      const c = calcs[id];
      if (!c) return sources[id] || { status: 'missing', data: [] };
      const ins = c.inputs.map((k) => dash.data(k));
      const bad = ins.find((s) => s.status !== 'ok');
      if (bad) return { status: bad.status, data: null };
      if (!c.cache || c.cache.refs.some((d, i) => d !== ins[i].data)) {
        let value, status = 'ok';
        try { value = c.fn(...ins.map((s) => s.data)); } catch (e) { console.error(e); status = 'error'; value = null; }
        c.cache = { refs: ins.map((s) => s.data), value, status };
      }
      return { status: c.cache.status, data: c.cache.value };
    },

    calc(id, spec) { calcs[id] = { inputs: spec.inputs || [], fn: spec.fn }; },

    draw(name, spec) {
      if (spec === undefined) { runDrawing(name); return; }
      draws.push({ name, spec });
      schedule();
    },
  });

  function runOn(el, spec, name) {
    try {
      if (typeof spec === 'function') { spec(el); return; }
      let m = mounted.get(el);
      if (!m) { m = { name, made: spec.mount ? spec.mount(el) : undefined }; mounted.set(el, m); }
      if (spec.update) spec.update(el, m.made);
    } catch (e) { console.error(`drawing "${name}" failed`, e); }
  }

  function runDrawing(name) {
    draws.filter((d) => d.name === name).forEach(({ spec }) => {
      document.querySelectorAll(`[data-draw="${name}"]`).forEach((el) => { runOn(el, spec, name); watch(el, name); });
    });
  }

  function runAll() { scheduled = false; [...new Set(draws.map((d) => d.name))].forEach(runDrawing); }
  function schedule() { if (!scheduled) { scheduled = true; requestAnimationFrame(runAll); } }

  // Redraw an element when its own width changes (charts are sized from clientWidth).
  const ro = 'ResizeObserver' in window ? new ResizeObserver((entries) => {
    entries.forEach((en) => {
      const el = en.target; const w = Math.round(en.contentRect.width);
      if (widths.get(el) === w) return;
      widths.set(el, w);
      const name = el.getAttribute('data-draw');
      draws.filter((d) => d.name === name).forEach(({ spec }) => runOn(el, spec, name));
    });
  }) : null;
  function watch(el) { if (ro && !widths.has(el)) { widths.set(el, Math.round(el.clientWidth)); ro.observe(el); } }

  document.addEventListener('DOMContentLoaded', schedule);
})();
