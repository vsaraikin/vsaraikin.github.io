// Click an image in a post to zoom it to fit the screen; click, Esc or scroll to close.
// The clone is laid out at its final size and animated from the original's box with a
// transform, so SVG diagrams are rasterized at full size and stay sharp.
(function () {
  var DURATION = 280;
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var open = null;

  function targetRect(img) {
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var MARGIN = vw < 700 ? 8 : 24;
    var r = img.getBoundingClientRect();
    var ratio = r.width / r.height;
    var isSvg = /\.svg(\?|#|$)/i.test(img.currentSrc || img.src);
    var maxW = vw - 2 * MARGIN, maxH = vh - 2 * MARGIN;
    if (!isSvg && img.naturalWidth) {            // don't blow up small photos past 1:1
      maxW = Math.min(maxW, img.naturalWidth);
      maxH = Math.min(maxH, img.naturalHeight);
    }
    var w = Math.min(maxW, maxH * ratio);
    var h = w / ratio;
    return { left: (vw - w) / 2, top: (vh - h) / 2, width: w, height: h };
  }

  function fromTransform(src, dst) {
    var s = src.width / dst.width;
    return 'translate(' + (src.left - dst.left) + 'px,' + (src.top - dst.top) + 'px) scale(' + s + ')';
  }

  function zoomIn(img) {
    var src = img.getBoundingClientRect();
    if (src.width >= targetRect(img).width - 1) return;   // already as big as it gets

    var overlay = document.createElement('div');
    overlay.className = 'zoom-overlay';
    var clone = img.cloneNode();
    clone.className = 'zoom-clone';
    clone.removeAttribute('loading');
    clone.alt = img.alt;
    var dst = targetRect(img);
    clone.style.left = dst.left + 'px';
    clone.style.top = dst.top + 'px';
    clone.style.width = dst.width + 'px';
    clone.style.height = dst.height + 'px';
    clone.style.transform = fromTransform(src, dst);

    document.body.appendChild(overlay);
    document.body.appendChild(clone);
    img.style.visibility = 'hidden';
    open = { img: img, clone: clone, overlay: overlay, scrollY: window.scrollY };

    clone.getBoundingClientRect();   // commit the start state before animating
    requestAnimationFrame(function () {
      overlay.classList.add('is-open');
      clone.style.transform = 'none';
    });
  }

  function zoomOut() {
    if (!open) return;
    var o = open;
    open = null;
    var src = o.img.getBoundingClientRect();
    var dst = o.clone.getBoundingClientRect();
    o.overlay.classList.remove('is-open');
    o.clone.style.transform = fromTransform(src, {
      left: parseFloat(o.clone.style.left), top: parseFloat(o.clone.style.top), width: dst.width
    });
    setTimeout(function () {
      o.img.style.visibility = '';
      o.clone.remove();
      o.overlay.remove();
    }, reduce ? 0 : DURATION);
  }

  document.addEventListener('click', function (e) {
    if (open) { zoomOut(); return; }
    var img = e.target.closest('.post-content img');
    if (!img || img.closest('a')) return;
    zoomIn(img);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') zoomOut(); });
  window.addEventListener('scroll', function () {
    if (open && Math.abs(window.scrollY - open.scrollY) > 40) zoomOut();
  }, { passive: true });
  window.addEventListener('resize', zoomOut);
})();
