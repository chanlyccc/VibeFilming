'use strict';

const bundledMedia = 'showcase-media/';
const sourceFile = location.protocol === 'file:' &&
  location.pathname.endsWith('/frontends/music_studio/case.html');
const mediaPath = sourceFile ? '../../outputs/interview_showcase/' + bundledMedia : bundledMedia;

if (sourceFile) {
  for (const attribute of ['src', 'poster', 'href']) {
    for (const element of document.querySelectorAll(`[${attribute}^="${bundledMedia}"]`)) {
      const filename = element.getAttribute(attribute).slice(bundledMedia.length);
      element.setAttribute(attribute, mediaPath + filename);
    }
  }
}

const film = document.querySelector('#film');
const comparison = document.querySelector('#comparison');
const compareStatus = document.querySelector('#compare-status');
const compareButtons = [...document.querySelectorAll('[data-compare]')];
const compareSets = {
  before: {
    label: '腾空动作修正前',
    description: '修正前 · 目标时刻到来时，人物仍在上升。',
  },
  after: {
    label: '腾空动作修正后',
    description: '修正后 · 目标时刻落在观察到的腾空高点区间内。',
  },
};

function playAt(video, seconds) {
  video.currentTime = seconds;
  video.play().catch(() => {
    // Native playback controls remain available if the browser blocks playback.
  });
}

function reveal(video) {
  const rect = video.getBoundingClientRect();
  if (rect.top < 80 || rect.bottom > window.innerHeight) {
    video.scrollIntoView({block: 'center'});
  }
}

const moments = [...document.querySelectorAll('.moment')];
document.querySelectorAll('[data-seek]').forEach(link => {
  link.addEventListener('click', event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    comparison.pause();
    playAt(film, Number(link.dataset.seek));
    reveal(film);
    moments.forEach(moment => moment.classList.toggle('is-current', moment === link));
  });
});

let activeComparison = 'before';
let pendingPosition = null;
comparison.addEventListener('loadedmetadata', () => {
  if (pendingPosition !== null) {
    comparison.currentTime = pendingPosition;
    pendingPosition = null;
  }
});

compareButtons.forEach(button => {
  button.addEventListener('click', () => {
    const name = button.dataset.compare;
    if (name === activeComparison) return;
    pendingPosition = pendingPosition ?? comparison.currentTime;
    const playing = !comparison.paused;
    const sample = compareSets[name];
    activeComparison = name;
    comparison.poster = mediaPath + name + '.jpg';
    comparison.src = mediaPath + name + '.mp4';
    comparison.setAttribute('aria-label', sample.label);
    compareStatus.textContent = sample.description;
    compareButtons.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
    if (playing) {
      comparison.play().catch(() => {});
    } else {
      comparison.load();
    }
  });
});

document.querySelector('[data-compare-seek]').addEventListener('click', () => {
  film.pause();
  pendingPosition = null;
  playAt(comparison, 1.69161);
  reveal(comparison);
});

film.addEventListener('play', () => comparison.pause());
comparison.addEventListener('play', () => film.pause());

const studioLinks = document.querySelectorAll('[data-local-studio]');
if (location.protocol === 'file:') {
  studioLinks.forEach(link => {
    link.href = new URL(link.getAttribute('href'), 'http://127.0.0.1:8770/').href;
    link.target = '_blank';
    link.rel = 'noopener';
  });
  document.querySelector('#offline-note').hidden = false;
  document.querySelector('#local-start').open = true;
}

const outline = [...document.querySelectorAll('.outline nav a')];
const chapters = outline.map(link => document.getElementById(link.hash.slice(1)));

function updateOutline() {
  let active = 0;
  for (const [index, section] of chapters.entries()) {
    if (section.getBoundingClientRect().top <= 150) active = index;
  }
  if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 3) {
    active = chapters.length - 1;
  }
  outline.forEach((link, index) => {
    if (index === active) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  });
}

window.addEventListener('scroll', updateOutline, {passive: true});
window.addEventListener('resize', updateOutline);
updateOutline();
