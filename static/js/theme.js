// Theme switch: Auto -> Light -> Dark -> Auto.
// Auto follows the visitor's local clock (light from 07:00 to 20:00, dark otherwise)
// and re-checks every minute, so an open tab flips at sunset without a reload.
// The inline script in baseof.html applies the same rule before first paint.
(function () {
  var KEY = 'theme';
  var DAY_START = 7, DAY_END = 20;
  var MODES = ['auto', 'light', 'dark'];
  var LABELS = { auto: 'Auto', light: 'Light', dark: 'Dark' };
  var ICONS = {
    auto: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/></svg>',
    light: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    dark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
  };
  var root = document.documentElement;

  function stored() {
    try { var v = localStorage.getItem(KEY); return v === 'light' || v === 'dark' ? v : 'auto'; }
    catch (e) { return 'auto'; }
  }
  function save(mode) {
    try { mode === 'auto' ? localStorage.removeItem(KEY) : localStorage.setItem(KEY, mode); } catch (e) {}
  }
  function byClock() {
    var h = new Date().getHours();
    return h >= DAY_START && h < DAY_END ? 'light' : 'dark';
  }
  function resolve(mode) { return mode === 'auto' ? byClock() : mode; }

  function apply(theme, animate) {
    if (root.dataset.theme === theme) return;
    if (animate) {
      root.classList.add('theme-anim');
      setTimeout(function () { root.classList.remove('theme-anim'); }, 320);
    }
    root.dataset.theme = theme;
  }

  var btn = document.querySelector('.theme-toggle');
  var mode = stored();

  function render() {
    if (!btn) return;
    var next = MODES[(MODES.indexOf(mode) + 1) % MODES.length];
    var hint = mode === 'auto'
      ? 'Theme follows your clock: light ' + DAY_START + ':00–' + DAY_END + ':00, dark otherwise'
      : 'Theme: ' + LABELS[mode];
    btn.innerHTML = ICONS[mode] + '<span>' + LABELS[mode] + '</span>';
    btn.title = hint + '. Click for ' + LABELS[next] + '.';
    btn.setAttribute('aria-label', hint + '. Switch to ' + LABELS[next]);
  }

  apply(resolve(mode), false);
  if (btn) {
    btn.hidden = false;
    btn.addEventListener('click', function () {
      mode = MODES[(MODES.indexOf(mode) + 1) % MODES.length];
      save(mode);
      apply(resolve(mode), true);
      render();
    });
    render();
  }

  function tick() { if (mode === 'auto') apply(byClock(), true); }
  setInterval(tick, 60 * 1000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) tick(); });

  // Keep several open tabs in sync
  window.addEventListener('storage', function (e) {
    if (e.key !== KEY) return;
    mode = stored();
    apply(resolve(mode), true);
    render();
  });
})();
