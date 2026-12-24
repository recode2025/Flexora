// Each original MP4 has ten lead-in frames, then two samples per Blender frame at 24 fps.
const scenes = [
  {
    id: 'mizi', frames: 96, fps: 12, preview: 28, name: ['MIZI', '白丝袜'], note: ['Two wooden dowels', '双棒撑开 · 单棒续撕'],
    description: ['Two dowels pull the MIZI stocking apart. Watch each vertical run grow as the loops let go, then follow one dowel under the rim.', '两根木棒撑开 MIZI 白丝袜。每一列线圈受力不同，竖纹也就长短不一。接着，一根木棒挑起破口上缘，继续撕开。'],
    moments: [[28, 'Spread', '双棒撑开'], [76, 'Lift', '单棒挑起'], [96, 'Withdraw', '退出留痕']]
  },
  {
    id: 'layers', name: ['Two layers', '双层手撕'], note: ['Knit under net', '内层针织，外层渔网'],
    description: ['One ply in the outer net breaks at frame 16. The other three snap one frame later.', '第 16 帧，外层渔网的一根网线先断一股。再往后一帧，剩下三股也断了。'],
    moments: [[15, 'Knit breaks', '内层断纱'], [16, 'One ply', '单股断开'], [17, 'All four', '整束断开']]
  },
  {
    id: 'knit', name: ['Knit & net', '逐针编织'], note: ['1,728 loops', '1,728 个线圈'],
    description: ['Gloved hands stretch knitted loops on the left and a fishnet on the right.', '左边的针织物逐针脱圈，右边的渔网逐线断开。'],
    moments: [[15, 'Yarn breaks', '断纱'], [16, 'Net snaps', '断线'], [27, 'Release', '松手']]
  },
  {
    id: 'fabrics', name: ['Three fabrics', '三种样布'], note: ['Stretch test', '双向拉伸'],
    description: ['Woven cloth splits diagonally, cross threads span a knit tear and a diamond net opens.', '机织物斜向撕裂，针织物留下横丝，菱形网眼逐根断开。'],
    moments: [[22, 'Knit runs', '针织物'], [23, 'Cloth tears', '机织物'], [27, 'Net snaps', '渔网']]
  },
  {
    id: 'grip', name: ['Hand grips', '双手拉扯'], note: ['Pinch and pull', '夹紧与松手'],
    description: ['Two grips pull a thin sheet and a net apart, then let go.', '双手拉开一层薄布和一片线网，然后松开。'],
    moments: [[7, 'Grip', '夹紧'], [14, 'First tear', '初裂'], [27, 'Release', '松手']]
  },
  {
    id: 'fitted', name: ['Fitted cloth', '贴身织物'], note: ['Curved surfaces', '曲面抓握'],
    description: ['Gloves lift two fitted fabrics away from a curved form before tearing them.', '双手从曲面上提起两种贴身织物，随后撕开。'],
    moments: [[12, 'First tear', '初裂'], [15, 'Net snaps', '断线'], [21, 'Tear spreads', '扩展']]
  },
  {
    id: 'sleeves', name: ['Sleeves', '内部撑开'], note: ['Pressure from inside', '模具膨胀'],
    description: ['An expanding form stretches two sleeves until the knit and the net both split.', '模具向外膨胀，依次撑破针织和渔网样布。'],
    moments: [[21, 'Knit runs', '初裂'], [25, 'Net snaps', '断线'], [46, 'Last break', '末次断裂']]
  }
];

const byId = id => document.getElementById(id);
const film = byId('film'), scrub = byId('scrub'), play = byId('play');
// Capture the same release-specific files used by the static player before
// switching scenes. Returning to MIZI must not load the old unversioned clip.
const release = document.documentElement.dataset.release;
const mizi = { poster: film.getAttribute('poster'), video: film.getAttribute('src') };
const posterFor = item => item.id === 'mizi' ? mizi.poster : 'media/' + item.id + '.jpg';
const query = new URLSearchParams(location.search);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let zh = query.get('lang') === 'zh';
let selected = scenes.find(scene => scene.id === query.get('scene')) || scenes[0];
let frame = 1;
let messageTimer, animation;
const tr = (en, cn) => zh ? cn : en;
const text = pair => tr(...pair);
const frameCount = () => selected.frames ?? 48;
const clamp = n => Math.max(1, Math.min(frameCount(), Math.round(n)));
const timeAt = n => (10 + (clamp(n) - 1) * 2 + 0.1) / 24;

// The second clip has its own solver. Keep the last spread sample on
// screen and label it explicitly once the single dowel takes over.
const loads = byId('loads');
let spread;
function showLoads() {
  if (!spread || loads.hidden || !loads.open) return;
  const row = spread.frames[Math.min(frame, 48) - 1];
  byId('forceFrame').textContent = frame > 48
    ? tr('Frame 48 · End of first pull', '第 48 帧 · 双棒已撤离')
    : tr('Frame ' + frame, '第 ' + frame + ' 帧');
  byId('leftLoad').textContent = row.left_N.toFixed(3) + ' N';
  byId('rightLoad').textContent = row.right_N.toFixed(3) + ' N';
  byId('dropTotal').textContent = row.counts.reduce((a, b) => a + b, 0);
  row.counts.forEach((count, index) => {
    const bar = spread.columns[index];
    bar.textContent = String(count);
    bar.style.setProperty('--bar', (2 * count / spread.peak) + 'rem');
  });
}
loads.ontoggle = showLoads;
byId('inspectTear').onclick = () => { seek(18); updateURL(); scrub.focus(); };

async function loadMeasurements() {
  if (location.protocol === 'file:' || typeof fetch !== 'function') return;
  // The optional report must never block playback, including on older mirrors.
  let frames;
  try {
    const response = await fetch(byId('miziReport').href);
    if (!response.ok) return;
    frames = (await response.json()).spread?.frames;
  } catch { return; }
  if (!Array.isArray(frames) || frames.length !== 48 || !frames.every((row, index) =>
    row?.frame === index + 1 && Number.isFinite(row.left_N) && Number.isFinite(row.right_N) &&
    Array.isArray(row.counts) && row.counts.length === 9 && row.counts.every(n => Number.isInteger(n) && n >= 0)
  )) return;
  const peak = Math.max(1, ...frames.flatMap(row => row.counts));
  const columns = frames[0].counts.map((_, index) => {
    const bar = document.createElement('span');
    byId(index === 0 ? 'ladder' : index <= 4 ? 'upperRuns' : 'lowerRuns').append(bar);
    return bar;
  });
  spread = { frames, peak, columns };
  loads.hidden = selected.id !== 'mizi';
  showLoads();
}

function showFrame(n) {
  if (frame !== clamp(n)) {
    byId('manual').hidden = true;
    byId('message').textContent = '';
  }
  frame = clamp(n);
  showLoads();
  scrub.value = frame;
  byId('current').textContent = String(frame).padStart(2, '0');
  scrub.setAttribute('aria-valuetext', tr('Frame ' + frame + ' of ' + frameCount(), '第 ' + frame + ' 帧，共 ' + frameCount() + ' 帧'));
}
function seek(n) {
  film.pause();
  showFrame(n);
  if (film.readyState >= 1) film.currentTime = timeAt(frame);
}
function updatePlay() {
  play.classList.toggle('playing', !film.paused);
  play.setAttribute('aria-label', film.paused ? tr('Play', '播放') : tr('Pause', '暂停'));
}
function resume() {
  if (film.currentTime >= timeAt(frameCount())) film.currentTime = timeAt(1);
  film.play().catch(updatePlay);
}
function toggle() {
  if (film.paused) resume();
  else seek(frame);
  updateURL();
}
function updateURL() {
  const url = new URL(location.href);
  url.search = new URLSearchParams({ v: release, scene: selected.id, lang: tr('en', 'zh') });
  if (film.paused) url.searchParams.set('frame', frame);
  if (location.protocol !== 'file:' && location.href !== url.href) history.replaceState(null, '', url);
  return url;
}
function renderScene() {
  const list = byId('scenes');
  scenes.forEach((item, index) => {
    let button = list.children[index];
    if (!button) {
      button = document.createElement('button');
      button.className = 'scene';
      const image = new Image();
      image.src = posterFor(item);
      image.alt = '';
      button.append(image, document.createElement('span'));
      list.append(button);
      button.onclick = () => {
        if (item === selected) { seek(1); resume(); updateURL(); return; }
        selected = item;
        loadScene();
        updateURL();
      };
    }
    button.setAttribute('aria-pressed', String(item === selected));
    const caption = button.lastChild;
    caption.textContent = text(item.name);
    const detail = document.createElement('small');
    detail.textContent = text(item.note);
    caption.append(detail);
  });
  byId('caption').textContent = text(selected.description);
  loads.hidden = !spread || selected.id !== 'mizi';
  scrub.max = String(frameCount());
  byId('total').textContent = String(frameCount());
  // Each clip plays 12 Blender frames per second. Show speed relative to its own scene.
  for (const option of byId('speed').children) {
    option.textContent = Number(option.value) * 12 / (selected.fps ?? 24) + '×';
  }
  const resource = ['mizi', 'layers'].includes(selected.id) ? selected.id : 'samples';
  for (const item of document.querySelectorAll('[data-resource]')) {
    item.hidden = item.dataset.resource !== resource;
  }
  byId('moments').replaceChildren(...selected.moments.map(([n, en, cn]) => {
    const button = document.createElement('button');
    const value = document.createElement('b');
    value.textContent = String(n).padStart(2, '0');
    button.append(value, tr(en, cn));
    button.setAttribute('aria-label', tr(en + ', frame ' + n, cn + '，第 ' + n + ' 帧'));
    button.onclick = () => { seek(n); updateURL(); scrub.focus({preventScroll: true}); };
    return button;
  }));
}
function translate() {
  document.documentElement.lang = zh ? 'zh-CN' : 'en';
  document.title = tr('Flexora — Open-source cloth tearing for Blender', 'Flexora — Blender 开源布料撕裂插件');
  byId('language').textContent = tr('中文', 'English');
  byId('language').lang = tr('zh-CN', 'en');
  for (const el of document.querySelectorAll('[data-zh]')) {
    el.dataset.en ??= el.textContent;
    el.textContent = tr(el.dataset.en, el.dataset.zh);
  }
  for (const link of document.querySelectorAll('[data-zh-href]')) {
    link.dataset.enHref ??= link.getAttribute('href');
    link.setAttribute('href', tr(link.dataset.enHref, link.dataset.zhHref));
  }
  for (const el of document.querySelectorAll('[data-label]')) {
    el.dataset.original ??= el.getAttribute('aria-label');
    el.setAttribute('aria-label', tr(el.dataset.original, el.dataset.label));
  }
}
function loadScene(start = 0) {
  const src = selected.id === 'mizi' ? mizi.video : 'media/' + selected.id + '.mp4';
  const preview = selected.preview ?? selected.moments[1][0];
  film.pause();
  byId('fallback').hidden = true;
  byId('fallback').firstChild.href = src;
  byId('manual').hidden = true;
  byId('message').textContent = '';
  film.poster = posterFor(selected);
  renderScene();
  showFrame(start || (reduced.matches ? preview : 1));
  updatePlay();
  film.onloadedmetadata = () => {
    film.playbackRate = Number(byId('speed').value);
    if (film.paused) seek(frame);
  };
  film.preload = 'auto';
  film.src = src;
  film.load();
  if (!start && !reduced.matches) {
    film.play().catch(error => {
      if (error.name === 'NotAllowedError' && film.paused && film.getAttribute('src') === src) {
        seek(preview);
      }
      updatePlay();
    });
  }
}
function syncFrame() {
  const n = clamp(1 + Math.floor((film.currentTime * 24 - 10) / 2));
  if (frame !== n) showFrame(n);
}
function tick() {
  if (!film.paused && !film.seeking) syncFrame();
  if (!film.paused) animation = requestAnimationFrame(tick);
}
film.controls = false;
film.muted = true;
byId('transport').hidden = false;
film.addEventListener('play', () => {
  updatePlay();
  cancelAnimationFrame(animation);
  tick();
});
film.addEventListener('pause', () => {
  updatePlay();
  if (film.paused) cancelAnimationFrame(animation);
});
// The native full-screen player can seek while paused.
film.addEventListener('seeked', syncFrame);
film.addEventListener('error', () => {byId('fallback').hidden = false;});
film.onclick = () => { if (!film.controls) toggle(); };
play.onclick = toggle;
reduced.addEventListener('change', () => { if (reduced.matches) film.pause(); });
scrub.oninput = () => seek(Number(scrub.value));
scrub.onchange = updateURL;
byId('speed').onchange = event => {film.playbackRate = Number(event.target.value);};
byId('language').onclick = () => {
  zh = !zh;
  translate();
  renderScene();
  byId('manual').hidden = true;
  byId('message').textContent = '';
  showFrame(frame);
  updatePlay();
  updateURL();
};
byId('expand').hidden = !(film.requestFullscreen || film.webkitEnterFullscreen);
byId('expand').onclick = async () => {
  if (film.requestFullscreen) {
    film.controls = true;
    try { await film.requestFullscreen(); } catch { film.controls = false; }
  } else film.webkitEnterFullscreen();
};
document.addEventListener('fullscreenchange', () => {film.controls = document.fullscreenElement === film;});
document.addEventListener('keydown', event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
  if (event.target.matches('select,a,video,input:not(#scrub)') || document.fullscreenElement) return;
  if (event.key === ' ') {
    // A focused button already handles Space. Keep focus on the slider after a jump.
    if (event.target.matches('button,summary')) return;
    if (!event.repeat) toggle();
  } else {
    if (event.target === scrub || !['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    seek(frame + (event.key === 'ArrowLeft' ? -1 : 1));
    updateURL();
  }
  event.preventDefault();
});
byId('share').onclick = async () => {
  seek(frame);
  const url = updateURL();
  url.hash = '';
  const copiedFrame = frame;
  const note = byId('message'), manual = byId('manual');
  clearTimeout(messageTimer);
  try {
    await navigator.clipboard.writeText(url.href);
    note.textContent = tr('Link to frame ' + copiedFrame + ' copied', '已复制第 ' + copiedFrame + ' 帧的链接');
    manual.hidden = true;
    messageTimer = setTimeout(() => {note.textContent = '';}, 3000);
  } catch {
    note.textContent = tr('Copy the link below', '请复制下方链接');
    manual.hidden = false;
    manual.value = url.href;
    manual.select();
  }
};
translate();
const initialFrame = Number(query.get('frame'));
loadScene(Number.isInteger(initialFrame) && initialFrame >= 1 && initialFrame <= frameCount() ? initialFrame : 0);
loadMeasurements();
