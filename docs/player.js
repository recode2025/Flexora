// Each original MP4 has ten lead-in frames, then two samples per Blender frame at 24 fps.
const scenes = [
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
const query = new URLSearchParams(location.search);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let zh = query.has('lang') ? query.get('lang') === 'zh' : /^zh/i.test(navigator.language);
let selected = scenes.find(scene => scene.id === query.get('scene')) || scenes[0];
let frame = 1;
let messageTimer;
const tr = (en, cn) => zh ? cn : en;
const text = pair => tr(...pair);
const clamp = n => Math.max(1, Math.min(48, Math.round(n)));
const timeAt = n => (10 + (clamp(n) - 1) * 2 + 0.1) / 24;

function showFrame(n) {
  if (frame !== clamp(n)) {
    byId('manual').hidden = true;
    byId('message').textContent = '';
  }
  frame = clamp(n);
  scrub.value = frame;
  byId('current').textContent = String(frame).padStart(2, '0');
  scrub.setAttribute('aria-valuetext', tr('Frame ' + frame + ' of 48', '第 ' + frame + ' 帧，共 48 帧'));
}
function seek(n) {
  film.pause();
  showFrame(n);
  film.currentTime = timeAt(frame);
}
function updatePlay() {
  play.classList.toggle('playing', !film.paused);
  play.setAttribute('aria-label', film.paused ? tr('Play', '播放') : tr('Pause', '暂停'));
}
function resume() {
  if (film.currentTime >= timeAt(48)) film.currentTime = timeAt(1);
  film.play().catch(updatePlay);
}
function toggle() {
  if (film.paused) resume();
  else film.pause();
}
function updateURL() {
  const url = new URL(location.href);
  url.search = new URLSearchParams({ scene: selected.id, lang: tr('en', 'zh') });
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
      image.src = 'media/' + item.id + '.jpg';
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
  film.setAttribute('aria-label', text(selected.description));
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
  for (const el of document.querySelectorAll('[data-label]')) {
    el.dataset.original ??= el.getAttribute('aria-label');
    el.setAttribute('aria-label', tr(el.dataset.original, el.dataset.label));
  }
  const guide = document.querySelector('.guide');
  guide.href = tr(guide.dataset.enUrl, guide.dataset.zhUrl);
  renderScene();
  showFrame(frame);
  updatePlay();
}
function loadScene(start = 0) {
  const src = 'media/' + selected.id;
  film.pause();
  byId('fallback').hidden = true;
  byId('fallback').firstChild.href = src + '.mp4';
  byId('manual').hidden = true;
  byId('message').textContent = '';
  film.poster = src + '.jpg';
  renderScene();
  const still = start || (reduced.matches ? selected.moments[0][0] + 5 : 1);
  showFrame(still);
  film.onloadedmetadata = () => {
    film.playbackRate = Number(byId('speed').value);
    if (start || reduced.matches) seek(still);
  };
  film.src = src + '.mp4';
  film.preload = 'auto';
  film.load();
  if (!start && !reduced.matches) resume();
}
function tick() {
  if (!film.paused && !film.seeking) {
    const n = clamp(1 + Math.floor((film.currentTime * 24 - 10) / 2));
    if (frame !== n) showFrame(n);
  }
  if (!film.paused) requestAnimationFrame(tick);
}
film.controls = false;
film.muted = true;
byId('transport').hidden = false;
film.addEventListener('play', () => {updatePlay(); tick();});
film.addEventListener('pause', updatePlay);
film.addEventListener('error', () => {byId('fallback').hidden = false;});
film.onclick = () => { if (!film.controls) toggle(); };
play.onclick = () => { toggle(); updateURL(); };
reduced.addEventListener('change', () => { if (reduced.matches) film.pause(); });
scrub.oninput = () => seek(Number(scrub.value));
scrub.onchange = updateURL;
byId('speed').onchange = event => {film.playbackRate = Number(event.target.value);};
byId('language').onclick = () => {zh = !zh; translate(); updateURL();};
byId('expand').hidden = !(film.requestFullscreen || film.webkitEnterFullscreen);
byId('expand').onclick = async () => {
  if (film.requestFullscreen) {
    film.controls = true;
    try { await film.requestFullscreen(); } catch { film.controls = false; }
  } else film.webkitEnterFullscreen();
};
document.addEventListener('fullscreenchange', () => {film.controls = document.fullscreenElement === film;});
document.addEventListener('keydown', event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.target.matches('select,input,a,button,video')) return;
  if (event.key === ' ') toggle();
  else if (event.key === 'ArrowLeft') seek(frame - 1);
  else if (event.key === 'ArrowRight') seek(frame + 1);
  else return;
  updateURL();
  event.preventDefault();
});
byId('share').onclick = async () => {
  film.pause();
  const url = updateURL();
  url.hash = '';
  const note = byId('message'), manual = byId('manual');
  clearTimeout(messageTimer);
  try {
    await navigator.clipboard.writeText(url.href);
    note.textContent = tr('Link to frame ' + frame + ' copied', '已复制第 ' + frame + ' 帧的链接');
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
loadScene(Number.isInteger(initialFrame) && initialFrame >= 1 && initialFrame <= 48 ? initialFrame : 0);
