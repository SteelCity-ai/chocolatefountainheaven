/* Chocolate Fountain Heaven — soft background music (STE-1096).

   One small control, bottom-left, on every page.

   Playback never starts by itself on a visitor's first visit: browsers block
   audio that starts without a click or key press, and a visitor who did not ask
   for sound should not hear any. The visitor presses the button once; the choice
   is remembered so the music can continue while they move between pages. When a
   browser refuses to resume on a new page, the control simply stays paused and
   the next press starts the music again.

   The track is the file Gerra sent (CFH WEBSITE MUSIC, 6 Dec 2026). */
(function () {
  'use strict';

  var SRC = 'audio/romansenykmusic-piano-inspiring-dream-154279.mp3';
  var KEY = 'cfh-background-music';
  var VOLUME = 0.25; /* background level, not a soundtrack */

  var store = {
    get: function () {
      try { return window.localStorage.getItem(KEY); } catch (e) { return null; }
    },
    set: function (value) {
      try { window.localStorage.setItem(KEY, value); } catch (e) { /* private mode: forget it */ }
    }
  };

  var audio = document.createElement('audio');
  audio.preload = 'none'; /* nothing is downloaded until the visitor presses play */
  audio.loop = true;
  audio.volume = VOLUME;
  audio.setAttribute('aria-hidden', 'true');
  audio.src = SRC;

  var button = document.createElement('button');
  button.type = 'button';
  button.id = 'background-music';
  button.className = 'music';
  button.setAttribute('aria-label', 'Background music');
  button.setAttribute('aria-pressed', 'false');
  button.innerHTML =
    '<span class="music__icon" aria-hidden="true">' +
    '<svg class="icon-play" viewBox="0 0 16 16" focusable="false"><path d="M4 2.5v11l9-5.5z"/></svg>' +
    '<svg class="icon-pause" viewBox="0 0 16 16" focusable="false"><path d="M4 2.5h3v11H4zM9 2.5h3v11H9z"/></svg>' +
    '</span><span class="music__label">Music</span>';

  var show = function (on) {
    button.setAttribute('aria-pressed', on ? 'true' : 'false');
    button.classList.toggle('is-on', on);
  };

  audio.addEventListener('play', function () { show(true); });
  audio.addEventListener('pause', function () { show(false); });

  /* A missing or unreadable file must not leave a dead button on the page. */
  audio.addEventListener('error', function () { button.hidden = true; });

  button.addEventListener('click', function () {
    if (audio.paused) {
      var started = audio.play();
      if (started && started.then) {
        started.then(function () { store.set('on'); }, function () { show(false); });
      } else {
        store.set('on');
      }
    } else {
      audio.pause();
      store.set('off');
    }
  });

  /* A page video with its own sound wins: the music steps aside, and the
     visitor can press the button again afterwards. */
  document.addEventListener('play', function (event) {
    var el = event.target;
    if (el && el !== audio && el.tagName === 'VIDEO' && !audio.paused) audio.pause();
  }, true);

  document.body.appendChild(audio);
  document.body.appendChild(button);

  /* Continue on the next page when the visitor already asked for music. */
  if (store.get() === 'on') {
    var resumed = audio.play();
    if (resumed && resumed.catch) {
      resumed.catch(function () { show(false); });
    }
  }
})();
