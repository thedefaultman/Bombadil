"""The scripts the browser hands (hands.py) run in a page, and the only ones they run.

As in overlay.py each script is fixed text, and what a caller sends reaches it as data: one JSON literal at
the end of an expression, or the argument of a function called on an element. There are three kinds here:

- `INSTALL` puts one object, `__bombadil`, into a world of its own in every frame: the listener that hears the
  person, and in the page's top frame the overlay that shows the machine's hands (the frame, the pointer, its
  ring and label).
- `CALLS` are the calls on that object: hold, glide, tap, letgo, watch and the rest.
- `ON` are functions called on one element, to say what it is or to set what cannot be typed.

Why it is shaped this way:

- Everything runs in an isolated world (`WORLD`): the page's own scripts can neither see these objects nor
  change the DOM functions they call, and the page's rules for scripts and styles (its CSP) do not stop them.
- The person's input is told from the machine's by a mark and never by time. The machine's pointer events
  carry a random `tangentialPressure`, its wheel a random fraction in `deltaX`, its keys a time stamp from the
  far future, and no real input carries any of them. An event the page made up itself is not trusted and is
  not heard at all. (The old mouse events and `click` have no room for a mark, so they say nothing.)
- In a page that was there before the hands (`late`) the page's own listeners come first and can keep an event
  from ours. There the same gestures are listened for a second time in the events that come after (`AGAIN`),
  and `heard` tells hands.py whether the machine's own mouse is heard at all: where it is not, the person's
  would not be either, and the hands stay off.
- A button that waits for the person can go without a press on it (sent with a key, discarded). What is round it
  is watched for that and nothing else is, so a page that draws a lot costs nothing. One of the same name that
  is drawn in its place takes over; after `GONE_S` with none it is said to be gone.
- The listener says that something was pressed and the name of a button or link, never which key, never a
  field's value and never the words of an editor. It is passive: nothing the person does is slowed or stopped.
- The one thing it stops is a press of the machine's own that has just missed what it was judged for (`meets`):
  between the last look and the press a page can still put something else there, and only the page itself can
  tell in time.
- The overlay is a `popover="manual"` element with a closed shadow root: a popover is drawn in the browser's
  top layer, above every z-index, and can be put above a page's own dialog again. It takes no click, no key
  and no focus.
- The frame does not move. An animation with no end would keep the page drawing for as long as the hands are
  on it.
- The overlay does not outlive its reason: it takes itself away when the page is left (a page kept for the
  Back button would come back with it), and when nobody has renewed it for a while (`keep`; the service may
  have died).
"""

import json

from . import overlay

WORLD = "bombadil"                  # the isolated world's name
BINDING = "__bombadilHands"         # how the listener speaks to the service: a function only that world has
TAG = "bombadil-hands"              # the overlay's element, the one thing of ours a page can see
KEEP_S = 100.0                      # an overlay nobody renewed for this long takes itself away
GONE_S = 1.5                        # a button that waits and is not there for this long has gone, not been redrawn

_INSTALL = r"""
  var had = globalThis.__bombadil;
  if (had) {
    if (had.mark === a.mark) { had.listen(); return true; }
    // Left by a service that is gone: its mark is not ours, and it would take our own input for a person's.
    had.off();
  }
  var FAR = 1e8;    // ms: the machine's keys are stamped months ahead
  var LONE = {Shift: 1, Control: 1, Alt: 1, AltGraph: 1, Meta: 1, CapsLock: 1, NumLock: 1, Fn: 1, OS: 1};
  var TYPES = ['pointermove', 'pointerdown', 'keydown', 'wheel', 'touchstart'];
  var AGAIN = ['pointerrawupdate', 'pointerup', 'keypress', 'keyup'];
  var REST = ['pointerup', 'mousedown', 'mouseup', 'click'];
  var top = window === window.top, quiet = false, wanted = null, sx = NaN, sy = NaN, seen = null;
  // Was there a page here already, with listeners of its own? One that is only just beginning has no element.
  var late = !!document.documentElement, mine = 0, down = false, keys = {}, focused = performance.now() - 1e3;
  var aim = null, slipped = false, until = 0;

  function say(o) { try { globalThis[a.binding](JSON.stringify(o)); } catch (e) {} }

  function ours(e) {
    if (/^key/.test(e.type)) return e.timeStamp - performance.now() > FAR;
    if (e.type === 'wheel') return e.deltaX !== 0 && Math.abs(e.deltaX - a.mark) < 1e-9;
    return e.tangentialPressure === a.mark;
  }

  // The name of the button or link an event is on: what a person would call it. A field gives its label,
  // never its value; an editor gives its label, never its words; anything else gives nothing.
  function label(e) {
    var n = e.composedPath()[0];
    if (n && n.nodeType !== 1) n = n.parentElement;
    if (!n || !n.closest) return '';
    var c = n.closest('button, a, input, textarea, select, summary, label, [role~=button], [role~=link], ' +
      '[role~=menuitem], [role~=menuitemcheckbox], [role~=menuitemradio], [role~=tab], [role~=checkbox], ' +
      '[role~=radio], [role~=switch], [role~=option], [role~=treeitem], [role~=textbox], [contenteditable]');
    return c ? called(c, n) : '';
  }
  function called(c, n) {
    var own = c.getAttribute('aria-label') || '', field = /^(input|textarea|select)$/.test(c.localName),
      said = '';
    if (field) {
      if (/^(button|submit|reset)$/.test(c.type)) said = c.value || (c.type === 'submit' ? 'Submit' : '');
      else said = (c.labels && c.labels[0] && !c.labels[0].querySelector('[contenteditable], textarea') &&
                   c.labels[0].innerText) || c.placeholder;
    } else if (!n.isContentEditable && !(c.parentElement && c.parentElement.isContentEditable) &&
               !c.querySelector('[contenteditable], input, textarea')) {
      said = c.innerText;
    }
    return String(own || said || c.title || '').replace(/\s+/g, ' ').trim().slice(0, 200);
  }

  // Has the first event of a gesture been kept from us? Then the second one counts for it. A key let go here may
  // have been pressed in another window, just before this one had the keyboard.
  function missed(e) {
    if (e.type === 'pointerup') { var was = down; down = false; return !was; }
    if (keys[e.code]) { if (e.type === 'keyup') delete keys[e.code]; return false; }
    if (e.type === 'keypress') return true;
    return !e.metaKey && performance.now() - focused > 1000;
  }

  function hear(e) {
    if (!e.isTrusted) return;
    if (e.type === 'pointerdown') until = 0;
    if (ours(e)) {
      if (e.type === 'pointermove' || e.type === 'pointerrawupdate') mine++;
      else if (e.type === 'pointerdown' && aim) meets(e);
      return;
    }
    if (e.type === 'keydown' || e.type === 'keypress' || e.type === 'keyup') {
      if (e.type === 'keydown') keys[e.code] = 1;
      else if (!missed(e)) return;
      if (wanted && wanted.enter && e.key === 'Enter' && on(e)) say({k: 'wanted'});
      else if (!quiet && !LONE[e.key]) say({k: 'key'});
      return;
    }
    if (e.type === 'pointerdown') down = true;
    if (e.type === 'pointerdown' || (e.type === 'pointerup' && missed(e))) {
      say({k: 'press', what: label(e)});
      return;
    }
    if (quiet || e.type === 'pointerup') return;
    if (e.type === 'pointermove' || e.type === 'pointerrawupdate') {
      if (Math.abs(e.screenX - sx) < 2 && Math.abs(e.screenY - sy) < 2) return;
      sx = e.screenX; sy = e.screenY;
      say({k: 'move', x: sx, y: sy});
      return;
    }
    say({k: e.type === 'wheel' ? 'wheel' : 'touch'});
  }

  // -- the machine's own press: does it land on what it was judged for? --

  // The page can put something else under the point in the few thousandths of a second a press is on its way.
  // Here nothing comes in between: what lands on something else is kept from the page, and hands.py hears of it.
  function meets(e) {
    var path = e.composedPath(), at = -1, i;
    for (i = 0; i < path.length && at < 0; i++) if (aim.indexOf(path[i]) >= 0) at = i;
    if (at < 0) slipped = !within(aim[0], e);
    for (i = 0; i < at; i++) if (path[i].nodeType === 1 && path[i].matches(PRESS)) slipped = true;
    aim = null;
    if (slipped) { until = performance.now() + 500; e.stopImmediatePropagation(); }
  }
  // The rest of a press that is kept from the page. One of the person's begins with a pointerdown of theirs, and
  // the click of a key has no count.
  function rest(e) {
    if (!e.isTrusted || performance.now() > until || (e.type === 'click' && !e.detail)) return;
    if (e.type === 'click') until = 0;
    e.stopImmediatePropagation();
    e.preventDefault();
  }
  // Inside a closed shadow root an event only names the host, so there the point decides.
  function within(el, e) {
    for (var r = el.getRootNode(); r && r.host; r = r.host.getRootNode()) {
      if (e.composedPath().indexOf(r.host) < 0) continue;
      var b = el.getBoundingClientRect();
      return e.clientX >= b.left && e.clientX <= b.right && e.clientY >= b.top && e.clientY <= b.bottom;
    }
    return false;
  }

  // Is this event on the button the machine stopped at? One the page has drawn anew is known by its name.
  function on(e) {
    if (e.composedPath().indexOf(wanted.el) >= 0) return true;
    return wanted.el.isConnected ? within(wanted.el, e) : same(label(e));
  }
  function clicked(e) { if (wanted && !wanted.enter && e.isTrusted && on(e)) say({k: 'wanted'}); }

  // -- the button that waits: is it still there? --

  // A name as it is compared: without what draws as nothing, on both sides.
  function tidy(s) {
    return String(s || '').replace(/[\p{DI}\p{Cf}\u2800]/gu, '').replace(/[\s\p{Cc}]+/gu, ' ').trim().slice(0, 80);
  }
  function same(name) { name = tidy(name); return !!name && wanted.names.indexOf(name) >= 0; }
  function there(el) {
    return el.isConnected && (!el.checkVisibility || el.checkVisibility({visibilityProperty: true}));
  }
  function middle(el) { var r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }
  // Those that are called the same, near and far.
  function alike() {
    var root = wanted.root.host && !wanted.root.host.isConnected ? document : wanted.root, out = [];
    var all = root.querySelectorAll(wanted.enter ? 'input, textarea, [contenteditable]'
      : 'button, a, input, summary, [role~=button], [role~=link], [role~=menuitem]');
    for (var i = 0; i < all.length && i < 3000; i++) if (same(called(all[i], all[i])) && there(all[i])) out.push(all[i]);
    return out;
  }
  function want(el, b) {
    if (wanted) { wanted.eye.disconnect(); wanted.size.disconnect(); clearTimeout(wanted.timer); }
    wanted = null;
    if (!el) return true;
    wanted = {el: el, enter: b.enter, root: el.getRootNode(), at: middle(el), since: 0, timer: 0,
      names: [tidy(b.name), tidy(called(el, el))], eye: new MutationObserver(touched),
      size: new ResizeObserver(function () { touched([]); })};
    wanted.old = new WeakSet(alike());
    watchOver();
    return true;
  }
  // Only what the button is in is looked at, one by one: none of it can go, or be put out of sight, unseen. What a
  // style sheet or a popover hides changes nothing there, and has no size any more.
  function watchOver() {
    wanted.eye.disconnect();
    wanted.size.disconnect();
    wanted.size.observe(wanted.el);
    for (var n = wanted.el; n; n = n.parentNode || n.host) {
      wanted.eye.observe(n, n.nodeType === 1 && n !== wanted.el
        ? {childList: true, attributes: true, attributeFilter: ['class', 'style', 'hidden', 'open']}
        : n === wanted.el ? {attributes: true, attributeFilter: ['class', 'style', 'hidden']} : {childList: true});
    }
  }
  function touched(l) {
    if (!wanted || wanted.timer) return;
    if (there(wanted.el)) {             // (in another place, when something was put somewhere else)
      if (l.some(function (m) { return m.type === 'childList'; })) watchOver();
      return;
    }
    wanted.since = performance.now();
    if (top) follow();                  // (nothing is pointed at while it is away)
    search();
  }
  function search() {
    var w = wanted, best = null, near = Infinity;
    if (!w) return;
    w.timer = 0;
    if (!there(w.el)) {
      var all = alike();
      for (var i = 0; i < all.length; i++) {        // a new one, and of several the nearest to where it was
        var at = middle(all[i]), far = Math.hypot(at[0] - w.at[0], at[1] - w.at[1]);
        if (!w.old.has(all[i]) && far < near) { best = all[i]; near = far; }
      }
      if (!best) {
        var left = w.since + a.gone - performance.now();
        if (left > 0) { w.timer = setTimeout(search, Math.min(250, left + 1)); return; }
        want(null);
        say({k: 'gone'});
        return;
      }
      w.el = best;
      w.root = best.getRootNode();
      w.old.add(best);
    }
    watchOver();
    say({k: 'back'});
  }

  // Back and Forward: in the browser's own bar, or a page that calls history.back(), which is not the person.
  function went(e) {
    if (e.isTrusted && !quiet && e.navigationType === 'traverse') say({k: e.userInitiated ? 'went' : 'itself'});
  }

  function looked() { say({k: 'seen', hidden: document.visibilityState === 'hidden'}); }
  function left(e) { if (e.persisted) off(); }     // kept for the Back button: ours must not be
  function scrolled() {
    if (top) follow();
    else if (wanted) say({k: 'scroll'});
  }
  function focusing(e) { if (e.target === window) focused = performance.now(); }
  function listen(stop) {
    var act = stop === true ? 'removeEventListener' : 'addEventListener';
    var how = {capture: true, passive: true};
    for (var i = 0; i < TYPES.length; i++) window[act](TYPES[i], hear, how);
    for (i = late ? 0 : AGAIN.length; i < AGAIN.length; i++) {
      if (stop === true || !quiet || AGAIN[i] !== 'pointerrawupdate') window[act](AGAIN[i], hear, how);
    }
    for (i = 0; i < REST.length; i++) window[act](REST[i], rest, {capture: true, passive: false});
    window[act]('focus', focusing, how);
    window[act]('click', clicked, how);
    if (window.navigation) window.navigation[act]('navigate', went, how);
    window[act]('pagehide', left, how);
    window[act]('scroll', scrolled, how);
    window[act]('resize', scrolled, how);
    if (top) {
      document[act]('visibilitychange', looked, how);
      document[act]('fullscreenchange', raise, how);
    }
  }

  // -- the overlay (the top frame's only) --

  var o = null, held = false, lease = 0;
  function put(n, k, v) { n.style.setProperty(k, v, 'important'); }
  function css(n, props) {
    put(n, 'all', 'initial');
    for (var k in props) put(n, k, props[k]);
    return n;
  }
  function still() {
    return a.still || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
  }
  function make(tag, props) {
    return css(document.createElementNS('http://www.w3.org/1999/xhtml', tag), props);
  }

  function build() {
    if (o || !document.documentElement) return !!o;
    var old = document.querySelectorAll(a.tag);
    for (var i = 0; i < old.length; i++) old[i].remove();
    var fade = still() ? 'none' : 'opacity 0.25s ease';
    var host = make(a.tag, {'position': 'fixed', 'inset': '0', 'display': 'block', 'width': 'auto',
      'height': 'auto', 'max-width': 'none', 'max-height': 'none', 'margin': '0', 'padding': '0',
      'border': '0', 'overflow': 'hidden', 'background': 'transparent', 'pointer-events': 'none',
      'z-index': '2147483647', 'color-scheme': 'normal'});
    host.setAttribute('aria-hidden', 'true');
    host.setAttribute('popover', 'manual');
    var root = host.attachShadow({mode: 'closed'});
    try {       // a page's own rule for every backdrop would lie over the whole page while ours is open
      var sheet = new CSSStyleSheet();
      sheet.replaceSync(':host::backdrop { display: none !important; background: none !important }');
      root.adoptedStyleSheets = [sheet];
    } catch (e) {}
    var frame = make('div', {'position': 'absolute', 'inset': '0', 'display': 'block',
      'box-sizing': 'border-box', 'border': a.thick + 'px solid ' + a.ring, 'border-radius': '0',
      'pointer-events': 'none', 'opacity': '0',
      'box-shadow': 'inset 0 0 22px 1px rgba(217,119,87,0.45)', 'transition': fade});
    var ring = make('div', {'position': 'absolute', 'left': '0', 'top': '0', 'width': '0', 'height': '0',
      'display': 'block', 'box-sizing': 'border-box', 'border': '2px solid ' + a.ring, 'border-radius': '8px',
      'box-shadow': '0 0 0 4px rgba(217,119,87,0.25)', 'pointer-events': 'none', 'opacity': '0',
      'transition': fade});
    var hand = make('div', {'position': 'absolute', 'left': '0', 'top': '0', 'width': '0', 'height': '0',
      'display': 'block', 'pointer-events': 'none', 'opacity': '0', 'will-change': 'transform'});
    var NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    var path = document.createElementNS(NS, 'path');
    path.setAttribute('d', 'M3 2 L3 18 L7.5 13.8 L10.6 21 L14 19.5 L10.9 12.5 L17 12.5 Z');
    path.setAttribute('fill', a.ring);
    path.setAttribute('stroke', '#ffffff');
    path.setAttribute('stroke-width', '1.6');
    path.setAttribute('stroke-linejoin', 'round');
    svg.appendChild(path);
    // (the tip of the arrow is at 3, 2 of its 24: the element is moved so that the tip is on the point)
    css(svg, {'position': 'absolute', 'left': '-3.5px', 'top': '-2.3px', 'width': '28px', 'height': '28px',
      'display': 'block', 'overflow': 'visible', 'pointer-events': 'none', 'transform-origin': '3.5px 2.3px',
      'filter': 'drop-shadow(0 1px 3px rgba(0,0,0,0.45))',
      'transition': still() ? 'none' : 'transform 0.09s ease'});
    var chip = make('div', {'position': 'absolute', 'left': '0', 'top': '0', 'display': 'block',
      'width': 'max-content', 'max-width': '320px', 'overflow': 'hidden', 'text-overflow': 'ellipsis',
      'white-space': 'nowrap', 'background': a.ring, 'color': '#ffffff', 'padding': '7px 11px',
      'font': '600 13px/1 system-ui, sans-serif', 'border-radius': '999px',
      'box-shadow': '0 2px 10px rgba(0,0,0,0.35)', 'pointer-events': 'none', 'transition': fade});
    hand.appendChild(svg);
    hand.appendChild(chip);
    root.appendChild(frame);
    root.appendChild(ring);
    root.appendChild(hand);
    o = {host: host, frame: frame, ring: ring, hand: hand, arrow: svg, chip: chip, shown: false, rest: null,
      on: false, step: 0, timers: []};
    return true;
  }

  function later(ms, fn) { if (o) o.timers.push(setTimeout(fn, ms)); }
  function hush() { while (o && o.timers.length) clearTimeout(o.timers.pop()); }

  // On top of everything, whatever the page has opened since: closing and opening the popover puts it last.
  function raise() {
    if (!o) return false;
    if (!o.host.isConnected) document.documentElement.appendChild(o.host);
    try {
      if (o.host.matches(':popover-open')) o.host.hidePopover();
      o.host.showPopover();
    } catch (e) {}      // (no popovers here: its z-index is all it has)
    return true;
  }
  function under() {
    if (!o || !o.host.isConnected) return true;
    var all = document.querySelectorAll(':modal, :popover-open, :fullscreen');
    for (var i = 0; i < all.length; i++) if (all[i] !== o.host) return true;
    return false;
  }

  function hold(b) {
    if (!top) return false;
    if (!document.documentElement) {      // the page has only just begun
      new MutationObserver(function (l, m) { if (document.documentElement) { m.disconnect(); hold(b); } })
        .observe(document, {childList: true});
      return true;
    }
    held = true;
    var fresh = !o;
    if (!build()) return false;
    if (fresh || (b && b.up) || under()) raise();
    if (fresh) o.frame.getBoundingClientRect();        // drawn once at nothing, so that it fades in
    put(o.frame, 'opacity', '1');
    keep(a.keep);
    return true;
  }

  function vw() { return o.host.clientWidth || document.documentElement.clientWidth || window.innerWidth; }
  function vh() { return o.host.clientHeight || document.documentElement.clientHeight || window.innerHeight; }
  function move(x, y) { put(o.hand, 'transform', 'translate(' + x + 'px,' + y + 'px)'); o.x = x; o.y = y; }
  function box(b) {
    put(o.ring, 'transform', 'translate(' + (b.x - 5) + 'px,' + (b.y - 5) + 'px)');
    put(o.ring, 'width', (b.w + 10) + 'px');
    put(o.ring, 'height', (b.h + 10) + 'px');
  }
  // The label hangs just under what the pointer is on, over it when there is no room, and never leaves the
  // window.
  function tag(b, x, y) {
    var w = o.chip.offsetWidth, h = o.chip.offsetHeight, small = b.h <= 90;
    var dy = small ? Math.max(24, b.y + b.h + 9 - y) : 26, dx = 13;
    if (y + dy + h > vh() - 8) dy = -(small ? y - b.y + 9 : 12) - h;
    if (y + dy < 8) dy = 26;
    if (x + dx + w > vw() - 8) dx = Math.max(8 - x, vw() - 8 - w - x);
    put(o.chip, 'left', dx + 'px');
    put(o.chip, 'top', dy + 'px');
  }

  function call(label) {
    o.chip.textContent = label || '';
    put(o.chip, 'opacity', label ? '1' : '0');
  }

  // The pointer goes to (x, y) in `ms`, its label with it; the promise is kept when it is there.
  function glide(g) {
    if (!hold({up: true})) return false;
    var step = ++o.step, ms = still() ? 0 : g.ms;
    hush();
    o.on = false;
    put(o.ring, 'opacity', '0');
    call(g.label);
    if (!o.shown) {
      put(o.hand, 'transition', 'none');
      move(g.from.x, g.from.y);
      put(o.hand, 'opacity', '1');
      o.hand.getBoundingClientRect();
      o.shown = true;
    }
    tag(g.box, g.x, g.y);
    put(o.hand, 'transition', ms ? 'transform ' + ms + 'ms cubic-bezier(0.3, 0, 0.2, 1)' : 'none');
    move(g.x, g.y);
    return new Promise(function (r) {
      later(ms, function () {
        if (o && o.step === step) { box(g.box); put(o.ring, 'opacity', '1'); }
        r(!!o && o.step === step);
      });
      setTimeout(function () { r(false); }, ms + 200);     // a glide that was put away is over too
    });
  }
  // What is pointed at has moved a little: go along, with no new glide.
  function nudge(g) {
    if (!o || !o.shown) return false;
    put(o.hand, 'transition', still() ? 'none' : 'transform 0.09s ease');
    tag(g.box, g.x, g.y);
    move(g.x, g.y);
    box(g.box);
    return true;
  }
  // The press: the arrow dips, and the ring goes with it, because what was pressed may not look the same
  // after.
  function tap() {
    if (!o) return false;
    if (!still()) {
      put(o.arrow, 'transform', 'scale(0.82)');
      later(110, function () { put(o.arrow, 'transform', 'none'); });
    }
    later(200, function () { put(o.ring, 'opacity', '0'); });
    return true;
  }
  // The act is over: the label and the ring stay long enough to be read, the pointer stays where it is.
  function rested(b) {
    if (!o) return false;
    o.rest = null;
    o.on = false;
    later(b.ms, function () { put(o.ring, 'opacity', '0'); put(o.chip, 'opacity', '0'); });
    return true;
  }

  // The pointer waits on `el` (or on a point inside the frame `el` is) and goes along when the page scrolls
  // or grows.
  function wait(el, b) {
    if (!o) return false;
    var r = el.getBoundingClientRect();
    o.rest = {el: el, x: b.x - r.left, y: b.y - r.top, bx: b.box.x - r.left, by: b.box.y - r.top, w: b.box.w,
              h: b.box.h, whole: b.whole};
    if (!o.sizes && window.ResizeObserver) o.sizes = new ResizeObserver(scrolled);
    if (o.sizes) {
      o.sizes.disconnect();
      o.sizes.observe(document.documentElement);
      if (document.body) o.sizes.observe(document.body);
    }
    return back(b);
  }
  // Back to what it waits on, after it was somewhere else. When that is out of sight the pointer is too,
  // until it comes into the window again.
  function back(b) {
    if (!o || !o.rest) return false;
    hush();
    put(o.arrow, 'transform', 'none');
    call(b.label);
    o.on = o.shown = true;
    o.rest.l = NaN;
    follow();
    return !o.rest.away;
  }
  function follow() {
    if (!o || !o.on) return;
    var p = o.rest, there = p.el.isConnected, r = there ? p.el.getBoundingClientRect() : null;
    if (there && r.left === p.l && r.top === p.t && !p.away) return;
    if (there) { p.l = r.left; p.t = r.top; }
    var x = there ? r.left + p.x : -1, y = there ? r.top + p.y : -1;
    p.away = !there || r.width < 1 || x < 0 || y < 0 || x > vw() || y > vh();
    put(o.hand, 'transition', 'none');
    put(o.hand, 'opacity', p.away ? '0' : '1');
    put(o.ring, 'opacity', p.away ? '0' : '1');
    if (p.away) return;
    var b = p.whole ? {x: r.left, y: r.top, w: r.width, h: r.height}
      : {x: r.left + p.bx, y: r.top + p.by, w: p.w, h: p.h};
    tag(b, x, y);
    move(x, y);
    box(b);
  }

  // The machine lets go. The pointer stays only where a button waits for the person.
  function letgo(b) {
    held = false;
    if (!o) return false;
    var step = ++o.step;
    hush();
    put(o.frame, 'opacity', '0');
    if (b.pointer) return true;
    o.on = false;
    put(o.hand, 'transition', still() ? 'none' : 'opacity 0.2s ease');
    put(o.hand, 'opacity', '0');
    put(o.ring, 'opacity', '0');
    if (still()) drop();
    else setTimeout(function () { if (o && o.step === step && !held) drop(); }, 300);
    return true;
  }
  function drop() {
    if (!o) return;
    hush();
    if (o.sizes) o.sizes.disconnect();
    o.host.remove();
    o = null;
  }
  function keep(ms) { clearTimeout(lease); lease = setTimeout(function () { held = false; drop(); }, ms); }

  // -- what an act changed --

  // Counts what changes in this frame from now on, so that "nothing happened" can be said.
  function watch() {
    if (seen) seen.m.disconnect();
    seen = {n: 0, at: performance.now(), m: new MutationObserver(function (l) {
      for (var i = 0; i < l.length; i++) {
        var t = l[i].target, k = l[i].addedNodes[0] || l[i].removedNodes[0];
        if ((o && t === o.host) || (k && k.localName === a.tag)) continue;
        seen.n++;
        seen.at = performance.now();
      }
    })};
    seen.m.observe(document, {subtree: true, childList: true, characterData: true, attributes: true});
    return true;
  }
  // Kept when nothing has changed for `ms`, or at `most`: how much changed since `watch`.
  function calm(b) {
    if (!seen) watch();
    var from = performance.now(), me = seen;
    return new Promise(function (r) {
      (function look() {
        var now = performance.now(), idle = now - Math.max(me.at, from - b.ms);
        if (idle >= b.ms || now - from >= b.most) { r({n: me.n, busy: idle < b.ms}); return; }
        setTimeout(look, Math.min(b.ms - idle, b.most - (now - from)) + 1);
      })();
    });
  }
  function unwatch() { if (seen) { seen.m.disconnect(); seen = null; } return true; }

  function off() {
    held = false;
    clearTimeout(lease);
    listen(true);
    unwatch();
    want(null);
    drop();
    delete globalThis.__bombadilWas;
    delete globalThis.__bombadil;
    return true;
  }
  globalThis.__bombadil = {mark: a.mark, listen: listen, off: off, hold: hold, glide: glide, nudge: nudge,
    tap: tap, rested: rested, wait: wait, back: back, letgo: letgo, keep: keep, watch: watch, calm: calm,
    unwatch: unwatch, want: want, aim: function (l) { aim = l; slipped = false; return true; },
    slipped: function () { aim = null; return slipped; },
    waiting: function () { return wanted && wanted.el; },
    heard: function () { return {mine: mine, late: late}; },
    quiet: function () {
      quiet = true;
      window.removeEventListener('pointerrawupdate', hear, {capture: true});    // (it comes a thousand times a second)
      return true;
    }};
  listen();
  return true;
"""

# What a press presses: the button, link or box it is on or in.
_PRESS = """
  var PRESS = 'button, a[href], area[href], input, select, textarea, summary, option, [role~=button], ' +
    '[role~=link], [role~=menuitem], [role~=menuitemcheckbox], [role~=menuitemradio], [role~=tab], ' +
    '[role~=checkbox], [role~=radio], [role~=switch], [role~=option], [role~=treeitem], [role~=combobox], ' +
    '[role~=textbox], [role~=searchbox], ' +
    '[contenteditable=""], [contenteditable=true], [contenteditable=plaintext-only]';
"""
INSTALL = "(function (a) {" + _PRESS + _INSTALL + "})"

# The calls on the installed object. A page that has none (it is being replaced) answers null, which the
# caller takes as "not there", not as an error.
_ASK = "(function (a) { var b = globalThis.__bombadil; return b ? %s : null; })"
CALLS = {name: _ASK % body for name, body in {
    "hold": "b.hold(a)", "glide": "b.glide(a)", "nudge": "b.nudge(a)", "tap": "b.tap()",
    "rested": "b.rested(a)", "back": "b.back(a)", "letgo": "b.letgo(a)",
    "keep": "(b.keep(a.ms), true)", "watch": "b.watch()",
    "calm": "b.calm(a)", "unwatch": "b.unwatch()",
    "off": "(b.mark === a.mark && b.off())", "quiet": "b.quiet()", "unwant": "b.want(null)",
    "waiting": "b.waiting()", "heard": "b.heard()", "slipped": "b.slipped()",
}.items()}

# Looks at a frame that need nothing installed.
CALLS["page"] = """(function (a) {
  return {url: location.href, title: document.title, hidden: document.visibilityState === 'hidden',
          ready: document.readyState, size: document.getElementsByTagName('*').length,
          w: window.innerWidth, h: window.innerHeight,
          apart: window.matchMedia('(display-mode: standalone)').matches,
          full: window.matchMedia('(display-mode: fullscreen)').matches};
})"""
# Is there a box in front of the page that asks something?
CALLS["asks"] = """(function (a) {
  var all = document.querySelectorAll('dialog[open], [role~=dialog], [role~=alertdialog], [aria-modal=true]');
  for (var i = 0; i < all.length; i++) {
    if (all[i].getClientRects().length && (!all[i].checkVisibility || all[i].checkVisibility({checkVisibilityCSS: true})))
      return true;
  }
  return false;
})"""
CALLS["links"] = """(function (a) {
  var out = [], l = document.links;
  for (var i = 0; i < l.length && out.length < a.max; i++) {
    if (/^https?:$/.test(l[i].protocol) && l[i].href.length <= a.long) out.push(l[i].href);
  }
  return out;
})"""
# The words a person can see. `innerText` stops at a shadow root, so the open ones are read after the rest.
CALLS["words"] = """(function (a) {
  if (!document.body) return '';
  var out = [document.body.innerText || ''], left = a.max - out[0].length, n = 0;
  (function inside(root) {
    var all = root.querySelectorAll('*');
    for (var i = 0; i < all.length && left > 0 && n < 5000; i++) {
      var s = all[i].shadowRoot;
      if (!s || !all[i].checkVisibility()) continue;
      n++;
      for (var k = s.firstElementChild; k; k = k.nextElementSibling) {
        if (/^(style|script|template)$/.test(k.localName)) continue;
        var t = (k.innerText || '').trim();
        if (t) { out.push(t); left -= t.length; }
      }
      inside(s);
    }
  })(document);
  return out.join('\\n').slice(0, a.max);
})"""
# What scrolls when a person turns the wheel in the middle of the page: the page, else the biggest box that
# can.
_SCROLLER = r"""
  function can(el) {
    if (el.scrollHeight - el.clientHeight < 2 || el.clientHeight < 40) return false;
    if (el === document.scrollingElement) return el.scrollTop > 0 ||
      getComputedStyle(el).overflowY !== 'hidden';
    return /^(auto|scroll|overlay)$/.test(getComputedStyle(el).overflowY);
  }
  function main() {
    var page = document.scrollingElement;
    if (page && can(page)) return page;
    var best = null, area = 0, all = document.querySelectorAll('*');
    for (var i = 0; i < all.length && i < 20000; i++) {
      if (all[i].scrollHeight - all[i].clientHeight < 2) continue;
      var r = all[i].getBoundingClientRect();
      var s = Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0)) *
        Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
      if (s > area && can(all[i])) { best = all[i]; area = s; }
    }
    return best;
  }
  function about(el) {
    if (!el) return {none: true};
    var page = el === document.scrollingElement, r = el.getBoundingClientRect();
    return {y: el.scrollTop, end: el.scrollHeight - el.clientHeight - el.scrollTop < 2, h: el.clientHeight,
            px: page ? innerWidth / 2 : (Math.max(r.left, 0) + Math.min(r.right, innerWidth)) / 2,
            py: page ? innerHeight / 2 : (Math.max(r.top, 0) + Math.min(r.bottom, innerHeight)) / 2};
  }
  function go(el, a) {
    if (!el) return {none: true};
    var how = a.still ? 'instant' : 'smooth';
    if (a.to === 'top') el.scrollTo({top: 0, behavior: how});
    else if (a.to === 'bottom') el.scrollTo({top: el.scrollHeight, behavior: how});
    else if (a.to) el.scrollBy({top: (a.to === 'up' ? -1 : 1) * el.clientHeight * 0.85, behavior: how});
    return about(el);
  }
"""
CALLS["scroller"] = "(function (a) {" + _SCROLLER + "  return go(main(), a);\n})"


# -- functions called on one element (`this`), with one argument of plain data --

_UP = "function up(n) { return n.assignedSlot || n.parentNode || n.host || null; }\n"
# What "about" and "beside" both need to look round a control.
_ROUND = _UP + r"""
  function plain(s, max) { return String(s == null ? '' : s).replace(/\s+/g, ' ').trim().slice(0, max); }
  function seen(el) { return el.checkVisibility ? el.checkVisibility({checkVisibilityCSS: true}) : true; }
  function drawn(el) {
    var r = el.getBoundingClientRect();
    return r.width > 2 && r.height > 2 && seen(el);
  }
  function labelled(el) {     // by the words of other things on the page
    var ids = (el.getAttribute('aria-labelledby') || '').split(/\s+/), root = el.getRootNode(), said = [];
    for (var i = 0; i < ids.length && root.getElementById; i++) {
      var by = ids[i] && root.getElementById(ids[i]);
      if (by) said.push(by.innerText || by.textContent);
    }
    return said.join(' ');
  }
  function pictured(el) {     // by the words of the picture in it
    var at = el.querySelector('img[alt]:not([alt=""]), svg[aria-label], svg > title');
    return at ? at.getAttribute('alt') || at.getAttribute('aria-label') || at.textContent : '';
  }
  // What a button is called, with the few words that can be read on it when its label says something else.
  function called(el) {
    var by = plain(labelled(el) || el.getAttribute('aria-label'), 120), on = by && read(el);
    if (by) return on && on.split(' ').length < 4 && by.toLowerCase().indexOf(on.toLowerCase()) < 0
      ? by + ' (' + on + ')' : by;
    return plain((el.localName === 'input' ? el.value ||
      (el.type === 'image' ? el.alt : el.type === 'submit' ? 'Submit' : '') : el.innerText || pictured(el)) ||
      el.title, 120);
  }
  // What can be read on a button. Its pictures are left out: some are drawn with a word that nobody sees.
  function read(el) {
    if (el.localName === 'input') return /^(submit|button|reset)$/.test(el.type) ? plain(el.value, 120) : '';
    var walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), out = [], n;
    while (out.length < 30 && (n = walk.nextNode())) {
      var pic = n.parentElement && n.parentElement.closest('[aria-hidden=true], i, svg, style, script, [class*=icon]');
      if (n.data.trim() && !(pic && pic !== el && el.contains(pic)) && seen(n.parentElement)) out.push(n.data);
    }
    return plain(out.join(' '), 120);
  }
  // Everything of a kind in a document or a part of one, the open shadow roots in it too.
  var left = 60000;
  function every(root, css) {
    var out = Array.prototype.slice.call(root.querySelectorAll(css)), all = root.querySelectorAll('*');
    for (var i = 0; i < all.length && left > 0; i++, left--) {
      if (all[i].shadowRoot) out = out.concat(every(all[i].shadowRoot, css));
    }
    return out;
  }
  // The buttons beside a box, the nearest first: those in the smallest thing round it that holds one, and those
  // in the next thing out that holds more.
  var PUSH = 'button, [role~=button], input[type=submit], input[type=button], input[type=image], a[onclick], ' +
    'a[href="#"], a:not([href])';
  function beside(el) {
    var me = el.getBoundingClientRect(), out = [], had = [];
    function away(b) {
      var r = b.getBoundingClientRect();
      return Math.max(r.left - me.right, me.left - r.right, 0) + Math.max(r.top - me.bottom, me.top - r.bottom, 0);
    }
    for (var n = up(el); n && out.length < 2; n = up(n)) {
      if (n.nodeType !== 1 && n.nodeType !== 11) continue;
      var now = every(n, PUSH).filter(function (b) {
        return had.indexOf(b) < 0 && !b.disabled && !b.contains(el) && drawn(b) && away(b) < 300 &&
          !(b.parentElement && b.parentElement.closest('button, [role~=button]'));
      });
      if (!now.length) continue;
      had = had.concat(now);
      out.push(now.sort(function (a, b) { return away(a) - away(b); }).slice(0, 4));
    }
    return out;
  }
"""

ON = {}
# Is the other element this one or inside it, across shadow roots, or its label (a box drawn by its own
# label)? "root": it is the component round this one, and at the point `at` nothing in its shadow root lies
# over this one.
ON["holds"] = "function (other, at) {\n  " + _UP + """
  for (var n = other; n; n = up(n)) if (n === this) return true;
  if (this.labels) for (var i = 0; i < this.labels.length; i++) {
    for (n = other; n; n = up(n)) if (n === this.labels[i]) return true;
  }
  var inner = this;
  for (var r = inner.getRootNode(); r && r.host; inner = r.host, r = inner.getRootNode()) {
    var all = r.elementsFromPoint(at.x, at.y), on = false;
    for (i = 0; i < all.length && !on; i++) {
      if (r.contains(all[i])) for (n = all[i]; n && !on; n = up(n)) on = n === inner;
      if (r.contains(all[i]) && !on) return false;
    }
    if (!on) return false;
    if (r.host === other) return 'root';
  }
  return false;
}"""
ON["here"] = "function () { return this.isConnected; }"
ON["label"] = "function () { return (this.labels && this.labels[0]) || null; }"
# The button, link or box that a press at this node presses: itself or the nearest one round it, and through a
# label the thing the label is for.
ON["control"] = "function () {\n  " + _UP + _PRESS + """
  for (var n = this; n; n = up(n)) {
    if (n.nodeType !== 1) continue;
    if (n.localName === 'label' && n.control) return n.control;
    if (n.matches(PRESS)) return n;
  }
  return null;
}"""
# Does a press at `hit` press this, and not a button or a link that is in it?
ON["bare"] = "function (hit) {\n  " + _UP + _PRESS + """
  for (var n = hit; n && n !== this; n = up(n)) if (n.nodeType === 1 && n.matches(PRESS)) return false;
  return true;
}"""
# Is there another one of its kind that is called the same but for the numbers? Then the number is what tells
# the two apart.
ON["twin"] = r"""function () {
  function words(el) {
    return ((el.getAttribute('aria-label') || (el.labels && el.labels[0] ? el.labels[0].textContent : '') ||
      el.textContent || el.getAttribute('placeholder') || el.title || '').slice(0, 400)
      .replace(/\(?\d[\d.,:]*\)?/g, ' ').replace(/\s+/g, ' ').trim());
  }
  var mine = words(this), all = this.getRootNode().querySelectorAll(this.localName);
  for (var i = 0; i < all.length && i < 5000; i++) {
    if (all[i] !== this && words(all[i]) === mine) return true;
  }
  return false;
}"""
# What the guard is told about a control (leaving.Target), read off the page round it.
# What a box holds is never told, only that some box holds something, and what that one is called (leaving.Box).
ON["about"] = "function () {\n  " + _ROUND + r"""
  // Of the box's own form; for a box in no form, any on the page that is in none either.
  function password(form) {
    var all = (form || document).querySelectorAll('input[type=password]');
    for (var i = 0; i < all.length; i++) if (seen(all[i]) && (form || !all[i].form)) return true;
    return false;
  }
  var el = this, tag = el.localName, type = String(el.type || '').toLowerCase();
  var form = el.form || el.closest('form');
  var BOXES = /^(text|search|url|tel|email|password|number|date|time|month|week|datetime-local|)$/;
  var editable = el.isContentEditable || tag === 'textarea' || (tag === 'input' && BOXES.test(type));
  var link = null, dialog = '', near = '', n, i;
  for (n = el; n && !link; n = up(n)) if (n.nodeType === 1 && n.localName === 'a' && n.href) link = n;
  for (n = el; n && !dialog; n = up(n)) {
    if (n.nodeType === 1 && n.matches('dialog, [role~=dialog], [role~=alertdialog], [aria-modal=true]')) {
      dialog = plain(n.innerText, 600) || ' ';
    }
  }
  // Does it say anything besides what is on its buttons? Where it does not, the question they answer is further out.
  function talks(n, words) {
    var all = n.querySelectorAll('button, [role~=button], input[type=submit], input[type=button], a'), left = words.length;
    for (var i = 0; i < all.length && i < 60; i++) left -= plain(all[i].innerText, 600).length + 1;
    return left > 3;
  }
  var mine = plain(el.innerText || el.value, 600).length, first = '', round = null;
  for (n = up(el); n && !near; n = up(n)) {
    if (n.nodeType !== 1 || n === document.body || n === document.documentElement) continue;
    var words = plain(n.innerText, 600), fixed = /^(fixed|sticky)$/.test(getComputedStyle(n).position);
    if (fixed || words.length > mine + 60 ||
        n.matches('section, article, aside, form, header, footer, nav, dialog, fieldset, [role~=region], ' +
          '[role~=dialog], [role~=alertdialog], [role~=banner], [role~=group]')) {
      if (talks(n, words)) near = words;
      first = first || words;
      round = round || n;
    }
  }
  if (!near && document.body) {      // a page that is no more than a question and its buttons
    near = plain(document.body.innerText, 601);
    if (near.length > 600) near = '';
  }
  near = near || first;
  // -- the boxes to write in, of its form and of the page --
  var WRITE = 'textarea, input, [contenteditable=""], [contenteditable=true], [contenteditable=plaintext-only]';
  function lines(n) { return n.localName !== 'input'; }
  function writable(n) {
    if (n.isContentEditable) { if (n.parentElement && n.parentElement.isContentEditable) return false; }
    else if (!/^(input|textarea)$/.test(n.localName) || n.disabled || n.readOnly ||
             (n.localName === 'input' && !/^(text|search|email|tel|url|password|)$/.test(n.type))) return false;
    return n.getAttribute('aria-readonly') !== 'true' && drawn(n);
  }
  function box(n, holds) {
    var by = n.labels && n.labels[0];
    if (by && by.querySelector('textarea, [contenteditable]')) by = null;     // its words would be in the label's
    return {input_type: n.localName === 'input' ? n.type : '', role: plain(n.getAttribute('role'), 40),
      name: plain(labelled(n) || n.getAttribute('aria-label') || (by && by.innerText) || n.title ||
        n.getAttribute('placeholder'), 120), ident: ident(n), lines: lines(n),
      search: !!n.closest('[role~=search], search'),
      much: /\p{L}/u.test(holds || '') || String(holds || '').replace(/\D/g, '').length > 5};
  }
  // What a box is known by from one hand to the next: what it is called, and never what it holds.
  function known(n) { var b = box(n); return b.name + '|' + b.ident; }
  function ident(n) {
    return plain([n.getAttribute('name'), n.id, n.getAttribute('placeholder')].filter(Boolean).join(' '), 200);
  }
  function held(n) {
    if (!n.isContentEditable) return n.type === 'password' ? '' : plain(n.value, 200);
    var words = plain(n.innerText, 200);      // (some editors draw their hint as words of their own)
    return words === plain(n.getAttribute('aria-placeholder') || n.getAttribute('data-placeholder') ||
      n.getAttribute('placeholder'), 200) ? '' : words;
  }
  // Every box that holds something, in this document and in the ones it can reach: the pages of its own site round it
  // and in it, and the closed part of a page it is in itself. Boxes of several lines first. And those that are empty.
  function written() {
    var out = [], blank = [], roots = [], w = window;
    try { while (w.parent !== w && w.parent.document) w = w.parent; } catch (e) {}
    (function go(at) {
      var d = null;
      try { d = at.document; if (!d || (at.frameElement && !seen(at.frameElement))) return; } catch (e) { return; }
      roots.push(d);
      for (var i = 0; i < at.frames.length && roots.length < 30; i++) go(at.frames[i]);
    })(w);
    for (var r = el.getRootNode(); r && r.host; r = r.host.getRootNode()) roots.push(r);
    roots.forEach(function (root) {
      if (root.designMode === 'on' && root.body && plain(root.body.innerText, 200)) {
        out.push({n: root.body, holds: 'x'});
        return;
      }
      every(root, WRITE).forEach(function (n) {
        if (!writable(n)) return;
        var holds = held(n);
        if (holds) out.push({n: n, holds: holds});
        else if (blank.length < 40) blank.push(known(n));
      });
    });
    out.sort(function (a, b) { return lines(b.n) - lines(a.n); });
    return {full: out.slice(0, 12).map(function (o) { return box(o.n, o.holds); }), blank: blank};
  }
  var mates = form ? Array.prototype.filter.call(form.elements, writable).concat(
    Array.prototype.filter.call(form.querySelectorAll('[contenteditable]'), writable)) : [];
  // Whether what is round it asks for something: a line to fill in, one of a few to choose, but no room for a letter.
  function asks(at) {
    var all = at ? at.querySelectorAll('input, select, textarea, [contenteditable], [role~=radio], [role~=combobox]') : [];
    for (var i = 0, picks = 0, ticks = 0; i < all.length && i < 300; i++) {
      var n = all[i], by = n.labels && n.labels[0];
      if (!(n.getClientRects().length && seen(n) || by && by.getClientRects().length && seen(by))) continue;
      if (n.localName === 'textarea' || n.isContentEditable) return false;
      if (n.type === 'checkbox') ticks++;
      else if (n.localName !== 'input' || n.type === 'radio' || BOXES.test(n.type)) picks++;
    }
    return picks > 0 || ticks > 1;
  }
  // A line of a list: the box the list belongs to, by its own word or because that box has the keyboard.
  var list = el.closest('[role~=option]') && el.closest('[role~=listbox]'), owner = null;
  if (list) {
    var root = el.getRootNode(), at = root.activeElement;
    if (list.id) owner = root.querySelector('input[aria-controls~="' + CSS.escape(list.id) + '"], ' +
      'input[aria-owns~="' + CSS.escape(list.id) + '"], textarea[aria-controls~="' + CSS.escape(list.id) + '"]');
    if (!owner && at && !list.contains(at) && /^(input|textarea)$/.test(at.localName)) owner = at;
  }
  // A link that does something when pressed, and does not only go somewhere. A script that only counts the visit is
  // none.
  var SENDS = '[data-method], [data-remote], [data-confirm], [data-turbo-method], [data-turbo-confirm], ' +
    '[hx-post], [hx-put], [hx-patch], [hx-delete]';
  var COUNTS = new RegExp('^\\s*(return\\s+)?(ga|gtag|fbq|_gaq\\.push|_paq\\.push|dataLayer\\.push|utag\\.\\w+|' +
    'plausible)\\s*\\([^;()]*\\);?\\s*$');
  function deed(a) {
    return !!a && (a.matches(SENDS) || (!!a.attributes.onclick && !COUNTS.test(a.getAttribute('onclick'))));
  }
  var button = null, pushes = !form && editable && tag === 'input' && type !== 'search' ? beside(el) : [];
  if (form) for (i = 0; i < form.elements.length && !button; i++) {
    var c = form.elements[i];
    if (c.type === 'submit') button = c;
  }
  var boxes = written(), host = location.hostname;
  if (!host) try { host = new URL(document.baseURI).hostname; } catch (e) {}
  return {host: host.toLowerCase(),
    lang: plain(document.documentElement.lang, 20).toLowerCase().split(/[-_]/)[0],
    tag: tag, input_type: tag === 'input' || tag === 'button' ? type : '',
    autocomplete: plain(el.getAttribute('autocomplete'), 80).toLowerCase(),
    ident: plain([el.getAttribute('name'), el.id, el.getAttribute('placeholder')].filter(Boolean)
      .join(' '), 200),
    href: link ? (link.href.slice ? link :      // (in a drawing it is an object, as the page wrote it)
      Object.assign(document.createElement('a'), {href: link.href.baseVal})).href.slice(0, 2000) : '',
    submit: (tag === 'button' && type === 'submit' && !!form) ||
      (tag === 'input' && /^(submit|image)$/.test(type)),
    form: !!form, form_method: form ? String(form.method || '').toLowerCase() : '',
    form_password: password(form),
    form_button: button ? called(button) : '', dialog: dialog.trim(), near: near, editable: editable,
    multiline: el.isContentEditable || tag === 'textarea' || el.getAttribute('aria-multiline') === 'true',
    form_writes: mates.length > 0 || (!!form && String(form.method).toLowerCase() === 'post'),
    only_box: mates.length === 1 ? box(mates[0]) : null, list_box: owner && owner !== el ? box(owner) : null,
    beside: (pushes[0] || []).map(called), beyond: (pushes[1] || []).map(called), asks: asks(form || round),
    popup: /^(true|menu|dialog|listbox|tree|grid)$/.test(el.getAttribute('aria-haspopup') || ''),
    deed: deed(link), written: boxes.full, blank: boxes.blank, box: editable ? known(el) : '',
    item: !!el.getAttribute('aria-activedescendant'),
    shown: editable || tag === 'select' ? '' : read(el), text: editable ? '' : called(el)};
}"""
# The button beside a box in no form that has this name: what a script presses for Enter there.
ON["beside"] = "function (name) {\n  " + _ROUND + """
  var out = beside(this), all = (out[0] || []).concat(out[1] || []);
  for (var i = 0; i < all.length; i++) if (called(all[i]) === name) return all[i];
  return all.length && !name ? all.filter(function (b) { return !called(b); })[0] || null : null;
}"""
# The line of a menu or a list that Enter would choose, while the keyboard stays on the box or the menu itself.
ON["item"] = """function () {
  var id = this.getAttribute && this.getAttribute('aria-activedescendant'), root = this.getRootNode();
  var at = this.ariaActiveDescendantElement || (id && root.getElementById ? root.getElementById(id) : null);
  return at && at.isConnected && at !== this ? at : null;
}"""
# The box to type in that a reference means: itself, the box its label is for, or the only box inside it.
ON["field"] = """function () {
  var BOX = 'input, textarea, select, [contenteditable=""], [contenteditable=true], ' +
    '[contenteditable=plaintext-only]';
  var el = this.nodeType === 1 ? this : this.parentElement;
  if (!el) return null;
  if (el.localName === 'label' && el.control) el = el.control;
  if (el.isContentEditable) {       // (in a document that is all an editor the root is editable too)
    while (el.parentElement && el.parentElement.isContentEditable && el !== document.body)
      el = el.parentElement;
    return el === document.documentElement ? document.body : el;
  }
  if (el.matches(BOX)) return el;
  var all = el.querySelectorAll(BOX);
  return all.length === 1 ? all[0] : null;
}"""
ON["kind"] = """function () {
  var type = String(this.type || '').toLowerCase(), kind = '';
  if (this.isContentEditable) kind = 'rich';
  else if (this.localName === 'textarea') kind = 'area';
  else if (this.localName === 'select') kind = 'select';
  else if (this.localName === 'input') {
    if (/^(date|time|month|week|datetime-local|color|range)$/.test(type)) kind = 'set';
    else if (/^(text|search|url|tel|email|password|number|)$/.test(type)) kind = 'text';
  }
  var shut = !!(this.disabled || this.readOnly) || this.getAttribute('aria-disabled') === 'true' ||
    this.getAttribute('aria-readonly') === 'true';
  return {kind: kind, type: type, shut: shut, multiple: !!this.multiple};
}"""
_VALUE = ("function val(el) { "
          "return el.isContentEditable ? el.innerText : String(el.value == null ? '' : el.value); }\n")
# Remembers in our own world what a box held, and says later whether it holds something else: neither value is
# given out.
ON["note"] = "function () { " + _VALUE + " globalThis.__bombadilWas = val(this); return true; }"
ON["changed"] = "function () { " + _VALUE + """
  var was = globalThis.__bombadilWas;
  delete globalThis.__bombadilWas;
  return val(this) !== was;
}"""
# The caret: everything chosen (what is typed takes its place) or at the end (what is typed goes after it).
ON["caret"] = """function (a) {
  if (this.isContentEditable) {
    var r = document.createRange(), s = window.getSelection();
    r.selectNodeContents(this);
    if (a.end) r.collapse(false);
    s.removeAllRanges();
    s.addRange(r);
    return true;
  }
  try {
    if (a.end) this.setSelectionRange(this.value.length, this.value.length);
    else this.select();
  } catch (e) { return false; }     // a number or an e-mail box has no caret for a script
  return true;
}"""
ON["empty"] = """function () {
  return this.isContentEditable ? !this.innerText.trim() : !this.value;
}"""
# `at` is what has the keyboard (HandTab.active): is it this box, or something in it?
ON["focused"] = "function (at) {\n  " + _UP + """
  for (var n = at; n; n = up(n)) if (n === this) return true;
  return this.isContentEditable && at.contains(this);
}"""
ON["focus"] = "function () { this.focus({preventScroll: true}); return true; }"
_TELL = """
  this.dispatchEvent(new Event('input', {bubbles: true, composed: true}));
  this.dispatchEvent(new Event('change', {bubbles: true}));
"""
# A date, a colour or a slider takes no typed text: its value is set, and the page is told as it would be.
ON["set"] = "function (a) {\n  var was = this.value;\n  this.value = a.text;" + """
  if (!this.value || (this.type !== 'range' && this.value !== a.text && !this.value.startsWith(a.text) &&
                      !a.text.startsWith(this.value))) { this.value = was; return false; }
""" + _TELL + "  return true;\n}"
ON["choose"] = r"""function (a) {
  function plain(s) { return String(s || '').normalize('NFKC').replace(/\s+/g, ' ').trim().toLowerCase(); }
  var want = plain(a.text), all = this.options, hit = null, part = [];
  for (var i = 0; i < all.length; i++) {
    if (all[i].disabled || (all[i].parentElement && all[i].parentElement.disabled)) continue;
    var said = plain(all[i].label || all[i].text);
    if (said === want) { hit = all[i]; break; }
    if (want && said.indexOf(want) >= 0) part.push(all[i]);
    if (!hit && plain(all[i].value) === want) hit = all[i];
  }
  if (!hit && part.length === 1) hit = part[0];
  if (!hit) return {found: false, several: part.length > 1};
  if (a.look) return {found: true, name: plain(hit.label || hit.text) ? (hit.label || hit.text) : ''};
  var was = hit.selected && !this.multiple;
  if (this.multiple) hit.selected = true; else this.selectedIndex = hit.index;
""" + _TELL + "  return {found: true, same: was};\n}"
ON["submit"] = """function () {
  var form = this.form || (this.closest && this.closest('form'));
  if (form) for (var i = 0; i < form.elements.length; i++) {
    if (form.elements[i].type === 'submit') return form.elements[i];
  }
  return null;
}"""
ON["reveal"] = """function (a) {
  this.scrollIntoView({block: 'center', inline: 'nearest', behavior: a.still ? 'instant' : 'smooth'});
  return true;
}"""
# Scrolls what this is in so that it stands `by` higher, and says by how much it does. The page goes before a box
# on it, and what does not carry this along (it is fixed, or sticks to the foot) is put back as it was.
ON["lift"] = "function (a) {\n  " + _UP + """
  var el = this, page = document.scrollingElement, all = page ? [page] : [], left = a.by, n, i;
  function top() { return el.getBoundingClientRect().top; }
  function to(box, y, how) { box.scrollTo({top: y, behavior: how}); }
  for (n = up(el); n; n = up(n)) {
    if (n.nodeType === 1 && n !== page &&
        /^(auto|scroll|overlay)$/.test(getComputedStyle(n).overflowY)) all.splice(1, 0, n);
  }
  // (a page that is held still, behind a box of its own, is not for scrolling)
  if (page && (getComputedStyle(page).overflowY === 'hidden' ||
      (document.body && getComputedStyle(document.body).overflowY === 'hidden'))) all.shift();
  for (i = 0; i < all.length && left >= 1; i++) {
    var box = all[i], room = box.scrollHeight - box.clientHeight - box.scrollTop;
    if (box !== page) room = Math.min(room, top() - box.getBoundingClientRect().top - box.clientTop - 4);
    if (room < 1) continue;
    var was = box.scrollTop, from = top();
    to(box, was + Math.min(left, room), 'instant');
    var now = box.scrollTop, rose = from - top();
    if (rose < 1) { to(box, was, 'instant'); continue; }
    left -= rose;
    if (!a.still) { to(box, was, 'instant'); to(box, now, 'smooth'); }
  }
  return a.by - left;
}"""
ON["scroller"] = "function (a) {" + _SCROLLER + """
  for (var n = this; n && n.nodeType === 1; n = n.parentElement || n.getRootNode().host || null) {
    if (can(n)) return go(n, a);
  }
  return {none: true};
}"""
ON["state"] = """function () {
  return [this.checked, this.selected, this.value === undefined ? null : String(this.value).length,
    this.scrollTop,
          this.getAttribute && this.getAttribute('aria-expanded'), this.open].join();
}"""
ON["wait"] = "function (a) { var b = globalThis.__bombadil; return b ? b.wait(this, a) : null; }"
ON["want"] = "function (a) { var b = globalThis.__bombadil; return b ? b.want(this, a) : null; }"
# The press that comes next is for this, which is or is in the others, or is what they are the label of.
ON["aim"] = """function (thing, hit) {
  var b = globalThis.__bombadil;
  return b ? b.aim([this, thing, hit]) : null;
}"""
ON["active"] = "function () { return this.activeElement; }"

FRAME_PX = 3        # the frame's line. Hyprland draws one of 1 px in the same orange round a focused window


def install(mark: float, still: bool) -> str:
    """The expression that puts the listener and the overlay into a frame. Twice does no harm."""
    return _said("install", INSTALL, {"mark": mark, "still": still, "binding": BINDING, "tag": TAG,
                                      "ring": overlay.RING, "thick": FRAME_PX, "keep": int(KEEP_S * 1000),
                                      "gone": int(GONE_S * 1000)})


def expression(name: str, args: dict | None = None) -> str:
    """The expression that makes one of the `CALLS` with `args` (JSON-able data)."""
    return _said(name, CALLS[name], args or {})


def _said(name: str, function: str, args: dict) -> str:
    # ASCII only, as in overlay.py: the data cannot be anything but a literal.
    return f"/*bombadil-hands:{name}*/\n{function}\n({json.dumps(args, ensure_ascii=True, allow_nan=False)})"
