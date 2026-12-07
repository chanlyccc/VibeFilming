(() => {
  'use strict';

  const icons = {
    film: 'M3 4h18v16H3z M7 4v16 M17 4v16 M3 9h4 M3 15h4 M17 9h4 M17 15h4',
    layout: 'M3 4h18v16H3z M3 13h18 M8 4v9',
    workflow: 'M4 3h6v5H4z M14 16h6v5h-6z M7 8v10h7 M7 12h10v4',
    layers: 'm12 3 9 5-9 5-9-5z M3 12l9 5 9-5 M3 16l9 5 9-5',
    plus: 'M12 5v14 M5 12h14',
    minus: 'M5 12h14',
    search: 'M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z',
    grid: 'M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z',
    list: 'M9 6h11 M9 12h11 M9 18h11 M4 6h1 M4 12h1 M4 18h1',
    play: 'M8 5l12 7-12 7z',
    pause: 'M9 5v14 M15 5v14',
    prev: 'M6 5v14 M18 6l-9 6 9 6z',
    next: 'M18 5v14 M6 6l9 6-9 6z',
    volume: 'M3 9h4l5-4v14l-5-4H3z M16 9a4 4 0 0 1 0 6 M18 6a8 8 0 0 1 0 12',
    muted: 'M3 9h4l5-4v14l-5-4H3z M16 9l5 6 M21 9l-5 6',
    expand: 'M9 4H4v5 M15 4h5v5 M9 20H4v-5 M15 20h5v-5',
    sliders: 'M4 6h7 M15 6h5 M11 4v4 M4 12h3 M11 12h9 M7 10v4 M4 18h12 M20 18h1 M16 16v4',
    check: 'm5 12 4 4L19 6',
    music: 'M9 17V5l11-2v12 M9 8l11-2 M9 17a3 2.5 0 1 1-6 0 3 2.5 0 0 1 6 0 M20 15a3 2.5 0 1 1-6 0 3 2.5 0 0 1 6 0',
    text: 'M4 4h16v16H4z M8 8h8 M12 8v8 M10 16h4',
    close: 'm6 6 12 12 M18 6 6 18',
    arrow: 'M5 12h14 M13 6l6 6-6 6',
    download: 'M12 3v12 m-5-5 5 5 5-5 M4 16v4h16v-4',
    file: 'M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h6',
  };
  const stages = [
    ['input', '素材与音频', '视觉与声音并行读取，汇总到分析 JSON。'],
    ['story', '剧本', '把音乐段落写成人物目标、行动和结果。'],
    ['director', 'Director Plan', '按剧情与时间码逐镜确定路线、动作和素材。'],
    ['assets', '参考与分镜', '确认拟采用的素材、场景和分镜。'],
    ['shots', '逐镜制作', '播放片段并查看已登记的执行回执。'],
    ['compose', '剪辑与字幕', '用同一帧轴拼接、铺音和叠歌词。'],
    ['review', '验收与交付', '复核动作、接缝和听感，保存对应版本。'],
  ];
  const statusLabels = {
    done: '完成', ready: '就绪', passed: '已验收', pending: '待开始', planned: '待执行',
    in_progress: '进行中', running: '制作中', submitted: '已提交', failed: '失败',
    blocked: '待处理', partial: '待验收', stale: '旧版本', skipped: '已跳过',
    not_applicable: '无输入', unknown: '待确认', error: '失败',
  };
  const mvPrompt = '按 VF 2.0 流程做一支音乐视频。并行分析音频和素材，先定故事，由 Director Plan 逐镜选择本地素材、普通模型或代码渲染。保留约定的音轨，按需加歌词并带声审片。';

  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function group(tag, cls, ...children) {
    const node = el(tag, null, cls);
    node.append(...children.filter(Boolean));
    return node;
  }

  function icon(name) {
    const ns = 'http://www.w3.org/2000/svg';
    const node = document.createElementNS(ns, 'svg');
    const path = document.createElementNS(ns, 'path');
    node.setAttribute('viewBox', '0 0 24 24');
    node.setAttribute('aria-hidden', 'true');
    node.setAttribute('focusable', 'false');
    path.setAttribute('d', icons[name]);
    node.append(path);
    return node;
  }

  function button(label, action, cls = 'vf-button', glyph) {
    const node = el('button', label, cls);
    node.type = 'button';
    if (glyph) node.prepend(icon(glyph));
    node.onclick = action;
    return node;
  }

  function iconButton(label, glyph, action) {
    const node = button('', action, 'vf-icon', glyph);
    node.title = label;
    node.setAttribute('aria-label', label);
    return node;
  }

  function link(label, href, {download = false, glyph = 'file'} = {}) {
    if (!href) return null;
    const node = group('a', 'vf-link', icon(glyph), el('span', label));
    node.href = href;
    if (download) node.download = '';
    return node;
  }

  function badge(status) {
    const node = el('span', statusLabels[status] || '待开始', 'vf-status');
    node.dataset.status = status;
    return node;
  }

  function tc(frame, fps = 24, withFrames = true) {
    const f = Math.max(0, Math.round(frame || 0));
    const pad = value => String(value).padStart(2, '0');
    const base = [Math.floor(f / (fps * 60)), Math.floor(f / fps) % 60].map(pad).join(':');
    return withFrames ? base + ':' + pad(f % fps) : base;
  }

  function seconds(value) {
    return Number.isFinite(value) ? value.toFixed(2) + ' s' : '—';
  }

  function image(url, cls) {
    if (!url) return null;
    const node = el('img', null, cls);
    node.src = url;
    node.alt = '';
    node.decoding = 'async';
    return node;
  }

  function create(root, actions) {
    let current = {};
    let signature;
    let mode = ['canvas','direction'].includes(actions.initialMode) && actions.canvasUrl ? actions.initialMode : 'edit';
    let phase = 'input';
    let binTab = 'shots';
    let binLayout = 'grid';
    let query = '';
    let selectedId;
    let inspectorTab = 'shot';
    let showInspector = true;
    let detailAvailability = {};
    let detailControls;
    let zoom = 100;
    let playFrame = 0;
    let player, viewerMedia, source, inspectorBody, binBody, timeline, transport, markers, readout, head, wave, rulerSeek;
    let muted = false;
    let waveKey;
    let waveData;
    let canvasPanel, canvasFrame, canvasEmpty, directionPanel, directionProject, directionRevision;
    const data = () => current.plan || {};
    const shots = () => data().shots || [];
    const fps = () => data().fps || 24;
    const frames = () => data().frames || 0;
    const selected = () => shots().find(shot => shot.id === selectedId);
    const canSeek = () => Boolean(player && current.film?.is_current);
    const base = (path, project = current.project) => project && path &&
      actions.apiUrl('/api/workbench/' + encodeURIComponent(project) + '/' + path.split('/').map(encodeURIComponent).join('/'));
    const artifact = label => link(label, base(current.artifacts?.[label]));

    function panelTitle(title, ...controls) {
      return group('header', 'vf-panel-title', el('h2', title), group('div', 'vf-tools', ...controls));
    }

    function setMode(next) {
      actions.resume();
      if (mode === next) return;
      closeSource();
      player?.pause();
      mode = next;
      actions.onModeChange?.(mode);
      render();
    }

    function tab(label, pressed, action, glyph) {
      const node = button(label, action, 'vf-tab', glyph);
      node.setAttribute('aria-pressed', String(pressed));
      return node;
    }

    function seek(frame, {play = false, useMaster = true, insideFrame = false} = {}) {
      if (useMaster && source) closeSource();
      const end = Math.max(0, (frames() || current.film?.frames || 1) - 1);
      playFrame = Math.max(0, Math.min(end, Math.round(frame)));
      if (canSeek()) {
        // Seek slightly inside the frame for visual inspection. Some decoders show
        // the preceding image when the exact boundary rounds down in media time.
        player.currentTime = (playFrame + (insideFrame ? 0.25 : 0)) / fps();
        if (play) player.play().catch(() => player.focus());
      }
      sync();
    }

    function selectShot(id, locate = true) {
      const shot = shots().find(row => row.id === id);
      if (!shot) return;
      selectedId = id;
      inspectorTab = 'shot';
      if (locate) seek(shot.start);
      refreshSelection();
    }

    function refreshSelection() {
      updateInspector();
      root.querySelectorAll('[data-shot]').forEach(node => {
        node.setAttribute('aria-pressed', String(node.dataset.shot === selectedId));
      });
    }

    function sync(fromVideo = false) {
      if (fromVideo && canSeek()) playFrame = Math.floor(player.currentTime * fps() + 1e-6);
      if (readout) readout.textContent = tc(playFrame, fps());
      if (rulerSeek) rulerSeek.value = playFrame;
      if (head) head.style.left = (frames() ? Math.min(100, playFrame / frames() * 100) : 0) + '%';
      markers?.forEach(([node, row]) => node.classList.toggle('is-playing', row.start <= playFrame && playFrame < row.end));
      if (transport) {
        const media = source?.media || player;
        const active = media && !media.paused;
        transport.replaceChildren(icon(active ? 'pause' : 'play'));
        transport.setAttribute('aria-label', active ? '暂停' : '播放');
        transport.title = active ? '暂停 · Space' : '播放 · Space';
      }
    }

    function closeSource() {
      if (!source) return;
      source.media.pause();
      source = null;
      if (viewerMedia?.isConnected) {
        viewerMedia.replaceChildren(master());
        const label = root.querySelector('.vf-view-label');
        if (label) label.textContent = '成片预览';
        updateSourceBack();
      }
      sync();
    }

    function openSource(shot) {
      if (!shot.media) return;
      player?.pause();
      if (source) source.media.pause();
      const media = el('video', null, 'vf-video');
      media.playsInline = true;
      media.muted = muted;
      media.controls = true;
      media.preload = 'metadata';
      media.setAttribute('aria-label', '源片段 ' + shot.title);
      media.src = base(shot.media) + '#t=' + shot.preview_range.map(value => value.toFixed(6)).join(',');
      source = {shot, media};
      viewerMedia.replaceChildren(media);
      root.querySelector('.vf-view-label').textContent = shot.title + ' · 源片段';
      updateSourceBack();
      media.addEventListener('play', () => sync());
      media.addEventListener('pause', () => sync());
      media.play().catch(() => media.focus());
      sync();
    }

    function updateSourceBack() {
      const back = root.querySelector('.vf-source-back');
      if (back) back.hidden = !source;
    }

    function emptyMonitor() {
      const sample = current.project ? null : current.sample;
      const background = sample && image(base(sample.poster, sample.id), 'vf-empty-poster');
      return group('div', 'vf-monitor-empty', background,
        group('div', 'vf-empty-copy', icon('film'),
          el('h3', current.project ? '等待成片' : '打开一个影片项目'),
          group('div', 'vf-tools',
            sample && button('打开《火种》', () => actions.sample(sample.id), 'vf-button primary', 'play'),
            current.project
              ? button('写制作需求', () => actions.prompt(mvPrompt), 'vf-button', 'arrow')
              : button('新建项目', actions.newProject, 'vf-button', 'plus'))));
    }

    function master() {
      const url = base(current.film?.media);
      if (!url) return emptyMonitor();
      if (!player || player.dataset.url !== url) {
        player?.pause();
        player = el('video', null, 'vf-video');
        player.preload = 'auto';
        player.playsInline = true;
        player.muted = muted;
        player.dataset.url = url;
        player.poster = base(shots().find(row => row.board)?.board) || '';
        player.setAttribute('aria-label', '播放项目成片');
        player.src = url;
        player.addEventListener('timeupdate', () => sync(true));
        player.addEventListener('play', () => sync());
        player.addEventListener('pause', () => sync());
        player.addEventListener('ended', () => sync());
        player.addEventListener('loadedmetadata', () => sync());
        player.onclick = togglePlayback;
      }
      return player;
    }

    function togglePlayback() {
      const media = source?.media || player;
      if (!media) return;
      if (media.paused) media.play().catch(() => media.focus());
      else media.pause();
    }

    function skipShot(offset) {
      if (!shots().length) return;
      const active = shots().findIndex(shot => shot.start <= playFrame && playFrame < shot.end);
      const row = shots()[Math.max(0, Math.min(shots().length - 1, active + offset))];
      selectShot(row.id);
    }

    function viewer() {
      const label = el('h2', source ? source.shot.title + ' · 源片段' : '成片预览', 'vf-view-label');
      const back = button('返回成片', closeSource, 'vf-button vf-source-back');
      back.hidden = !source;
      const size = data().width && data().height ? data().width + ' × ' + data().height : '';
      viewerMedia = group('div', 'vf-monitor', source?.media || master());
      const viewerScreen = group('div', 'vf-view-screen', viewerMedia);
      readout = el('time', tc(playFrame, fps()), 'vf-readout');
      const endTime = el('span', '/ ' + tc(frames() || current.film?.frames, fps()), 'vf-view-total');
      transport = iconButton('播放', 'play', togglePlayback);
      transport.classList.add('vf-play');
      transport.disabled = !player && !source;
      const volume = iconButton(muted ? '取消静音' : '静音', muted ? 'muted' : 'volume', () => {
        muted = !muted;
        if (player) player.muted = muted;
        if (source) source.media.muted = muted;
        volume.replaceChildren(icon(muted ? 'muted' : 'volume'));
        volume.title = muted ? '取消静音' : '静音';
        volume.setAttribute('aria-label', volume.title);
      });
      const fullscreen = iconButton('全屏预览', 'expand', () => {
        if (document.fullscreenElement) document.exitFullscreen();
        else viewerScreen.requestFullscreen?.().catch(() => {});
      });
      return group('section', 'vf-viewer',
        group('header', 'vf-panel-title', label, group('div', 'vf-tools',
          current.film?.media && current.film.status !== 'passed' && badge(current.film.status), back,
          size && el('span', size, 'vf-meta'))), viewerScreen,
        group('div', 'vf-transport',
          group('div', 'vf-time-pair', readout, endTime),
          group('div', 'vf-playback',
            iconButton('上一镜头', 'prev', () => skipShot(-1)), transport,
            iconButton('下一镜头', 'next', () => skipShot(1))),
          group('div', 'vf-tools vf-view-utils', volume, fullscreen)));
    }

    function binRows() {
      if (binTab === 'audio') {
        const tracks = current.input?.tracks || [];
        return tracks.map(track => {
          const audio = track.path && el('audio');
          if (audio) {
            audio.src = base(track.path);
            audio.controls = true;
            audio.preload = 'none';
          }
          return group('article', 'vf-bin-audio',
            group('div', 'vf-file-icon', icon('music')),
            el('strong', track.title), el('p', [
              track.role === 'soundtrack' ? '成片主轨' : '参考音轨',
              seconds(track.duration), Number.isFinite(track.bpm) && Math.round(track.bpm) + ' BPM',
            ].filter(Boolean).join(' · ')), audio);
        });
      }
      const q = query.trim().toLocaleLowerCase();
      return shots().filter(row => [row.title, row.tool, row.source_title]
        .some(value => value?.toLocaleLowerCase().includes(q))).map(row => {
        const item = button('', () => selectShot(row.id), 'vf-bin-item');
        item.dataset.shot = row.id;
        item.setAttribute('aria-pressed', String(row.id === selectedId));
        item.ondblclick = () => row.media && openSource(row);
        item.append(group('div', 'vf-thumb', image(base(row.board)), !row.board && icon('film'),
          el('span', tc(row.end - row.start, fps()), 'vf-thumb-length')),
          group('div', 'vf-thumb-copy', el('strong', row.title), el('span', row.tool)));
        return item;
      });
    }

    function updateBin() {
      const rows = binRows();
      binBody.className = 'vf-bin-body ' + (binTab === 'audio' ? 'is-audio' : binLayout === 'list' ? 'is-list' : '');
      binBody.replaceChildren(...rows);
      if (!rows.length) {
        const label = query && binTab === 'shots' ? '未找到符合搜索的镜头' : binTab === 'audio' ? '暂无已分析音频' : '导演定稿后，镜头会出现在这里';
        binBody.append(el('p', label, 'vf-empty-line'));
      }
    }

    function library() {
      const importBox = group('details', 'vf-import');
      const trigger = group('summary', 'vf-icon', icon('plus'));
      trigger.title = '导入素材';
      trigger.setAttribute('aria-label', '导入素材');
      const upload = (label, kind) => button(label, () => {
        importBox.open = false;
        actions.upload(kind);
      }, 'vf-menu-item');
      importBox.append(trigger, group('div', 'vf-menu', upload('导入视频', 'video'), upload('导入图片', 'image'), upload('导入音频', 'audio')));
      const listToggle = iconButton('切换素材列表布局', binLayout === 'grid' ? 'list' : 'grid', () => {
        binLayout = binLayout === 'grid' ? 'list' : 'grid';
        listToggle.replaceChildren(icon(binLayout === 'grid' ? 'list' : 'grid'));
        updateBin();
      });
      const search = el('input');
      search.type = 'search';
      search.placeholder = '搜索镜头';
      search.value = query;
      search.setAttribute('aria-label', '搜索镜头');
      search.oninput = () => { query = search.value; updateBin(); };
      const filter = group('label', 'vf-search', icon('search'), search);
      filter.hidden = binTab !== 'shots';
      const shotTab = tab('镜头', binTab === 'shots', () => changeTab('shots'));
      const audioTab = tab('音频', binTab === 'audio', () => changeTab('audio'));
      const changeTab = next => {
        binTab = next;
        shotTab.setAttribute('aria-pressed', String(binTab === 'shots'));
        audioTab.setAttribute('aria-pressed', String(binTab === 'audio'));
        filter.hidden = binTab !== 'shots';
        listToggle.hidden = filter.hidden;
        updateBin();
      };
      listToggle.hidden = filter.hidden;
      binBody = el('div');
      updateBin();
      return group('aside', 'vf-library',
        panelTitle('素材库', listToggle, importBox),
        group('div', 'vf-local-tabs', shotTab, audioTab),
        filter, binBody);
    }

    function info(label, value) {
      return value != null && group('div', null, el('dt', label), el('dd', value));
    }

    function updateInspector() {
      if (!inspectorBody) return;
      root.querySelectorAll('[data-inspector-tab]').forEach(node => {
        node.setAttribute('aria-pressed', String(node.dataset.inspectorTab === inspectorTab));
      });
      const shot = selected();
      if (inspectorTab === 'captions') {
        const rows = (data().captions || []).map(row => button('', () => seek(row.start_frame), 'vf-caption-line'));
        rows.forEach((node, index) => {
          const row = data().captions[index];
          node.append(el('time', tc(row.start_frame, fps())), el('span', row.text));
        });
        inspectorBody.replaceChildren(...rows);
        if (!rows.length) inspectorBody.append(el('p', '暂无字幕', 'vf-empty-line'));
        return;
      }
      if (!shot) {
        inspectorBody.replaceChildren(el('p', '选择一个镜头查看执行信息。', 'vf-empty-line'));
        return;
      }
      const musicActions = (shot.music_actions || []).map(action => {
        const row = button('', () => seek(action.frame), 'vf-caption-line');
        const candidate = action.status === 'candidate' ? '（候选）' : '';
        row.append(el('time', tc(action.frame, fps())), el('span', action.id + candidate));
        return row;
      });
      const transition = shot.transition;
      const hits = (data().impacts || []).filter(hit => shot.start <= hit.frame && hit.frame < shot.end);
      const detail = group('div', 'vf-inspect-shot',
        group('div', 'vf-inspect-heading', el('h3', shot.title), badge(shot.status)),
        group('div', 'vf-shot-position', el('span', tc(shot.start, fps())), el('span', '—'),
          el('span', tc(shot.end, fps()))),
        shot.board && image(base(shot.board), 'vf-inspect-image'),
        group('dl', 'vf-fields',
          info('执行工具', shot.tool), info('镜头长度', seconds((shot.end - shot.start) / fps())),
          info('片源', shot.source_title),
          shot.source_range?.every(Number.isFinite) && info('原片区间', shot.source_range.map(seconds).join(' – ')),
          shot.end_snap && info('切点贴拍', `${shot.end_snap.event}${shot.end_snap.status === 'candidate' ? '（候选）' : ''}`),
          shot.action && info('动作落点', tc(shot.action.target_frame, fps()))),
        group('div', 'vf-inspect-actions',
          shot.media && button('播放源片段', () => openSource(shot), 'vf-button', 'play'),
          artifactLink(shot.receipt, '镜头回执')),
        el('h4', '导演选型'), el('p', shot.reason || '等待导演方案。'),
        shot.build && el('p', shot.build));
      if (musicActions.length) detail.append(el('h4', '镜头内音乐动作'), ...musicActions);
      if (transition?.match) {
        const hit = button('', () => seek(transition.pivot_frame), 'vf-caption-line');
        hit.append(el('time', tc(transition.pivot_frame, fps())),
          el('span', transition.anchor?.id || '转场中心'));
        detail.append(el('h4', transition.kind === 'aperture' ? '光阑接镜' : '方向接镜'),
          el('p', transition.match), hit,
          el('p', `${tc(transition.start_frame, fps())} – ${tc(transition.end_frame, fps())}`, 'vf-meta'));
      }
      if (hits.length) {
        detail.append(el('h4', '重音动效'), ...hits.map(hit => {
          const row = button('', () => seek(hit.frame), 'vf-caption-line');
          row.append(el('time', tc(hit.frame, fps())), el('span',
            [hit.kind === 'scan' ? '扫描回弹' : '回弹', hit.anchor.id].join(' · ')));
          return row;
        }));
      }
      inspectorBody.replaceChildren(detail);
    }

    function artifactLink(path, label) {
      return link(label, base(path));
    }

    function inspector() {
      inspectorBody = el('div', null, 'vf-inspector-body');
      const shotTab = tab('镜头属性', inspectorTab === 'shot', () => changeTab('shot'));
      const captionsTab = tab('歌词字幕', inspectorTab === 'captions', () => changeTab('captions'));
      shotTab.dataset.inspectorTab = 'shot';
      captionsTab.dataset.inspectorTab = 'captions';
      const changeTab = next => {
        inspectorTab = next;
        updateInspector();
      };
      updateInspector();
      return group('aside', 'vf-inspector',
        panelTitle('检查器', iconButton('隐藏检查器', 'close', toggleInspector)),
        group('div', 'vf-local-tabs', shotTab, captionsTab), inspectorBody);
    }

    function toggleInspector() {
      showInspector = !showInspector;
      const upper = root.querySelector('.vf-upper');
      const panel = root.querySelector('.vf-inspector');
      if (upper) upper.classList.toggle('inspector-closed', !showInspector);
      if (panel) panel.hidden = !showInspector;
      const control = root.querySelector('.vf-inspector-toggle');
      if (control) control.setAttribute('aria-pressed', String(showInspector));
    }

    function track(label, glyph) {
      return group('div', 'vf-track-label', icon(glyph), el('span', label));
    }

    function clip(node, begin, end) {
      const total = Math.max(1, frames());
      node.style.left = (begin / total * 100) + '%';
      node.style.width = ((end - begin) / total * 100) + '%';
      return node;
    }

    function drawWave() {
      if (!wave?.isConnected || !waveData?.peaks?.length) return;
      const box = wave.getBoundingClientRect();
      if (!box.width) return;
      const ratio = window.devicePixelRatio || 1;
      const w = Math.min(9000, Math.round(box.width * ratio));
      const h = Math.round(box.height * ratio);
      if (!h) return;
      wave.width = w;
      wave.height = h;
      const ctx = wave.getContext('2d');
      const peaks = waveData.peaks;
      ctx.strokeStyle = '#63c6a8';
      ctx.globalAlpha = .78;
      ctx.lineWidth = ratio;
      ctx.beginPath();
      const count = Math.min(peaks.length, Math.ceil(w / (2 * ratio)));
      for (let n = 0; n < count; n++) {
        const x = n * w / count;
        const value = peaks[Math.floor(n * peaks.length / count)];
        const amp = Math.max(.8 * ratio, Math.sqrt(value) * h * .44);
        ctx.moveTo(x, h / 2 - amp);
        ctx.lineTo(x, h / 2 + amp);
      }
      ctx.stroke();
    }

    function applyWave() {
      if (wave && waveData?.peaks?.length) {
        clip(wave.parentNode, waveData.start_frame, waveData.end_frame);
        requestAnimationFrame(drawWave);
      }
    }

    function loadWave() {
      const available = (current.film?.is_current && current.film.audio) || data().soundtrack?.path;
      const key = available && [current.project, data().revision, current.film?.media].join('/');
      if (waveKey === key) return;
      waveKey = key;
      waveData = null;
      if (!key) return;
      fetch(base('waveform.json') + '?version=' + encodeURIComponent(key))
        .then(response => response.ok ? response.json() : null)
        .then(result => {
          if (waveKey === key) { waveData = result; applyWave(); }
        }).catch(() => {});
    }

    function rulerTicks(ruler, width) {
      ruler.replaceChildren();
      const total = frames();
      if (!total) return;
      const targetStep = total / fps() / Math.max(2, width / 100);
      const step = ([.25, .5, 1, 2, 3, 5, 10, 15, 30, 60, 120, 300, 600]
        .find(value => value >= targetStep) || 1200) * fps();
      for (let f = 0; f < total; f += step) {
        const tick = el('span', tc(f, fps(), step < fps()), 'vf-tick');
        tick.style.left = f / total * 100 + '%';
        ruler.append(tick);
      }
    }

    function renderTimeline() {
      const ruler = el('div', null, 'vf-ruler');
      rulerSeek = el('input');
      rulerSeek.type = 'range';
      rulerSeek.className = 'vf-seek';
      rulerSeek.min = '0';
      rulerSeek.max = Math.max(0, frames() - 1);
      rulerSeek.value = playFrame;
      rulerSeek.disabled = !frames();
      rulerSeek.setAttribute('aria-label', '跳转到时间轴帧');
      rulerSeek.oninput = () => seek(Number(rulerSeek.value));
      function scrub(event) {
        const rect = ruler.getBoundingClientRect();
        seek((event.clientX - rect.left) / rect.width * frames());
      }
      ruler.addEventListener('pointerdown', event => {
        if (event.button !== 0 || !frames()) return;
        ruler.setPointerCapture(event.pointerId);
        scrub(event);
      });
      ruler.addEventListener('pointermove', event => {
        if (ruler.hasPointerCapture(event.pointerId)) scrub(event);
      });
      const caps = el('div', null, 'vf-lane vf-caps-lane');
      for (const item of data().captions || []) {
        const node = button(item.text, () => seek(item.start_frame), 'vf-caption-clip');
        node.title = item.text + ' · ' + tc(item.start_frame, fps());
        caps.append(clip(node, item.start_frame, item.end_frame));
      }
      const lane = el('div', null, 'vf-lane vf-video-lane');
      markers = shots().map(shot => {
        const control = button('', () => selectShot(shot.id), 'vf-video-clip');
        control.dataset.shot = shot.id;
        control.dataset.route = shot.route;
        control.setAttribute('aria-pressed', String(shot.id === selectedId));
        control.title = [shot.title, shot.tool, tc(shot.start, fps())].join(' · ');
        control.setAttribute('aria-label', control.title);
        control.ondblclick = () => shot.media && openSource(shot);
        control.append(image(base(shot.board)), el('span', shot.title));
        lane.append(clip(control, shot.start, shot.end));
        return [control, shot];
      });
      if (!shots().length) lane.append(el('span', '镜头会按已编译的 Director Plan 排列', 'vf-empty-track'));
      const cueMark = (frame, label, cls, onClick) => {
        const mark = button('', onClick, `vf-cue-mark ${cls}`);
        mark.style.left = frame / Math.max(1, frames()) * 100 + '%';
        mark.title = label + ' · ' + tc(frame, fps());
        mark.setAttribute('aria-label', mark.title);
        return mark;
      };
      for (const shot of shots()) {
        if (shot.transition?.match) lane.append(cueMark(shot.transition.pivot_frame,
          shot.transition.match, 'vf-transition-mark', () => selectShot(shot.id)));
      }
      const hasAudio = current.film?.is_current && current.film.audio || data().soundtrack?.path;
      wave = hasAudio ? el('canvas') : null;
      const audioLabel = current.film?.is_current && current.film.audio ? '成片音轨' : '计划音轨';
      const sound = wave && group('div', 'vf-audio-clip', el('span', audioLabel), wave);
      const audio = group('div', 'vf-lane vf-audio-lane', sound);
      for (const hit of data().impacts || []) {
        audio.append(cueMark(hit.frame, hit.anchor.id, 'vf-impact-mark', () => seek(hit.frame)));
      }
      const labels = group('div', 'vf-track-labels', el('span', '轨道', 'vf-track-label vf-ruler-label'),
        track('字幕', 'text'), track('画面', 'film'), track('音频', 'music'));
      head = el('div', null, 'vf-playhead');
      const lanes = group('div', 'vf-lanes', group('div', 'vf-ruler-box', ruler, rulerSeek), caps, lane, audio, head);
      timeline = group('div', 'vf-timeline-scroll', group('div', 'vf-track-grid', labels, lanes));
      const zoomInput = el('input');
      zoomInput.type = 'range';
      zoomInput.min = '100';
      zoomInput.max = '400';
      zoomInput.step = '25';
      zoomInput.value = zoom;
      zoomInput.setAttribute('aria-label', '时间轴缩放');
      function sizeLanes() {
        const viewWidth = timeline.clientWidth - labels.offsetWidth;
        if (viewWidth < 1) return;
        lanes.style.width = (viewWidth * zoom / 100) + 'px';
        rulerTicks(ruler, lanes.offsetWidth);
        drawWave();
      }
      function setZoom(value) {
        zoom = Math.min(400, Math.max(100, value));
        zoomInput.value = zoom;
        sizeLanes();
        const position = playFrame / Math.max(1, frames()) * lanes.offsetWidth;
        if (position < timeline.scrollLeft || position > timeline.scrollLeft + timeline.clientWidth - labels.offsetWidth) {
          timeline.scrollLeft = Math.max(0, position - (timeline.clientWidth - labels.offsetWidth) / 2);
        }
      }
      zoomInput.oninput = () => setZoom(Number(zoomInput.value));
      const fit = button('适合', () => { setZoom(100); timeline.scrollLeft = 0; }, 'vf-button vf-fit');
      const inspect = iconButton('切换检查器', 'sliders', toggleInspector);
      inspect.classList.add('vf-inspector-toggle');
      inspect.setAttribute('aria-pressed', String(showInspector));
      const toolbar = group('header', 'vf-panel-title vf-timeline-title',
        group('div', 'vf-timeline-name', icon('layers'), el('h2', '时间轴'), el('span', fps() + ' fps', 'vf-meta')),
        group('div', 'vf-tools',
          iconButton('缩小时间轴', 'minus', () => setZoom(zoom - 25)), zoomInput,
          iconButton('放大时间轴', 'plus', () => setZoom(zoom + 25)), fit, inspect));
      const ro = new ResizeObserver(entries => {
        if (!entries[0]?.target.isConnected) return;
        sizeLanes();
      });
      ro.observe(timeline);
      resizeObserver = ro;
      requestAnimationFrame(() => { applyWave(); sizeLanes(); });
      return group('section', 'vf-timeline', toolbar, timeline,
        group('footer', 'vf-timeline-footer',
          el('span', shots().length + ' 个镜头 · ' + (data().captions?.length || 0) + ' 条字幕'),
          el('span', '空格 播放 / 暂停　← → 逐帧', 'vf-key-hint'),
          el('span', tc(frames(), fps()), 'vf-total-time')));
    }

    let resizeObserver;
    function editor() {
      const properties = inspector();
      properties.hidden = !showInspector;
      return group('div', 'vf-editor',
        group('div', 'vf-upper' + (showInspector ? '' : ' inspector-closed'), library(), viewer(), properties),
        renderTimeline());
    }

    function workflow() {
      const byId = new Map((current.stages || []).map(row => [row.id, row.status]));
      const stageList = el('div', null, 'vf-work-list');
      for (const [id, name] of stages) {
        const item = button('', () => { phase = id; render(); }, 'vf-work-step');
        item.setAttribute('aria-pressed', String(id === phase));
        item.append(el('span', name), badge(byId.get(id)));
        stageList.append(item);
      }
      const [, title, description] = stages.find(row => row[0] === phase) || stages[0];
      const body = group('article', 'vf-work-detail', el('h2', title), el('p', description));
      const tools = group('div', 'vf-artifacts');
      if (phase === 'input') {
        const inputs = [['视觉素材', 'video', 'film', current.input?.counts?.visual], ['音频', 'audio', 'music', current.input?.counts?.audio]];
        body.append(group('div', 'vf-work-inputs', ...inputs.map(([name, kind, glyph, count]) => group('article', 'vf-work-card',
          icon(glyph), el('h3', name), el('p', (count || 0) + ' 个输入'),
          button('上传' + name, () => actions.upload(kind), 'vf-button', 'plus')))));
        for (const row of current.input?.tracks || []) {
          body.append(group('details', 'vf-track-evidence', el('summary', row.title),
            ...row.sections.map(section => el('p', seconds(section.start_s) + ' – ' + seconds(section.end_s) + ' · ' + section.creative_hint))));
        }
        for (const error of current.input?.errors || []) if (error) body.append(el('p', error, 'vf-warning'));
        if (artifact('分析 JSON')) tools.append(artifact('分析 JSON'));
      } else if (phase === 'story') {
        tools.append(...[artifact('剧本'), artifact('分析 JSON')].filter(Boolean));
      } else if (phase === 'director') {
        const routes = [['reuse', '素材复用'], ['video', '普通视频模型'], ['code2video', 'Code2Video']];
        body.append(group('div', 'vf-work-inputs', ...routes.map(([key, label]) => {
          const chosen = shots().filter(shot => shot.route === key);
          return group('article', 'vf-work-card', el('h3', label), el('p', chosen.length + ' 个镜头'),
            el('span', [...new Set(chosen.map(shot => shot.tool))].join(' · ')));
        })));
        for (const renderer of data().renderers || []) {
          body.append(el('p', renderer.label + ' · ' + (renderer.verified ? '实渲通过' : renderer.error ? '测试失败' : renderer.available ? '运行时可用' : '未就绪')));
        }
        if (data().error) body.append(el('p', data().error, 'vf-warning'));
        tools.append(...[artifact('导演计划'), artifact('渲染器清单'), artifact('选段记录')].filter(Boolean));
      } else if (phase === 'assets' || phase === 'shots') {
        body.append(button('打开镜头时间轴', () => setMode('edit'), 'vf-button', 'layout'));
        tools.append(...[artifact('选段记录'), artifact('素材署名'), artifact('渲染器清单')].filter(Boolean));
      } else {
        body.append(button('查看成片交付', () => setMode('delivery'), 'vf-button', 'download'));
        tools.append(...[artifact('成片时间轴'), artifact('验收记录'), artifact('交付清单')].filter(Boolean));
      }
      body.append(tools);
      detailControls = group('div', 'vf-artifacts vf-detail-controls');
      updateDetails();
      return group('section', 'vf-document',
        group('header', 'vf-doc-heading', el('h1', '制作流程'),
          group('div', 'vf-tools',
            actions.canvasUrl && button('导演总览', () => setMode('direction'),'vf-button','workflow'),
            actions.canvasUrl && current.project && button('详细工作流画布', () => setMode('canvas'), 'vf-button', 'layers'),
            link('整体架构', 'vf2-architecture.html', {glyph: 'workflow'}))),
        group('div', 'vf-work-grid', group('aside', null, stageList, detailControls), body));
    }

    function updateDetails() {
      if (!detailControls) return;
      detailControls.replaceChildren(...[
        detailAvailability.music && button('历史音乐工作台', actions.musicDetails, 'vf-button', 'music'),
      ].filter(Boolean));
    }

    function directionView() {
      const project = current.project || null;
      const revision = [data().revision, current.film?.timeline, current.film?.status, current.input?.status, data().ready].join('|');
      if (directionPanel && directionProject === project) {
        if (project && revision !== directionRevision) {
          const frame = directionPanel.querySelector('iframe');
          frame.src = frame.src;
        }
        directionRevision = revision;
        return directionPanel;
      }
      directionProject = project;
      directionRevision = revision;
      const shell = el('section', null, 'vf-direction');
      const boardArea = el('div', null, 'vf-direction-board');
      if (project) {
        const frame = el('iframe', '', 'vf-canvas-frame');
        frame.title = 'L0 至 L5 导演架构画布';
        const canvasURL = actions.canvasUrl(project);
        const boardURL = new URL('direction.html', canvasURL).href;
        // An already-running Studio process can still be serving the previous API.
        // Its existing canvas stays usable when it picks up this new JS asset.
        fetch(boardURL, {method:'HEAD'}).then(reply => {
          frame.src = reply.ok ? boardURL : canvasURL;
        }).catch(() => { frame.src = canvasURL; });
        boardArea.append(frame);
      } else {
        boardArea.append(el('h1','导演总览'),el('p','从文字、音乐或参考画面开始，先定故事和视觉基准，再逐镜选择制作工具。'),
          el('p','输入 → 创意规划 → 审美中台 → 路由生成 → 质量门禁 → 合成交付'),
          button('打开或新建项目', actions.newProject, 'vf-button primary','plus'));
      }
      const notes = el('textarea');
      notes.rows = 4;
      notes.placeholder = '例如：副歌第一句缺少冲击；保留开场和人声。';
      notes.setAttribute('aria-label','本轮导演反馈');
      const subject = el('select');
      subject.setAttribute('aria-label','改片方向');
      for (const opt of ['局部改片','加强重音或词头','增加玩法与场内合成','改善转场和色调']) subject.add(new Option(opt,opt));
      const range = el('input');
      range.placeholder = '例如 00:20–00:22';
      range.setAttribute('aria-label','必改时间范围');
      const lock = el('input');
      lock.placeholder = '例如 开场、原声、字幕';
      lock.setAttribute('aria-label','希望保留');
      const label = (text,node) => group('label','vf-direction-field',el('span',text),node);
      const submit = button('带入导演对话', () => {
        const parts = ['使用 VF2 的 vf2-mv-revision、vf2-scene-compositing 和 vf2-mv-art-direction。',subject.value,
          range.value.trim() && '必改区间 '+range.value.trim(),lock.value.trim() && '保留 '+lock.value.trim(),notes.value.trim(),
          '先检查当前母片的动作与声音，提出不同的镜头做法，由 Director Plan 选定并带声复验。'];
        actions.prompt(parts.filter(Boolean).join('。'));
      }, 'vf-button primary','arrow');
      const aside = group('aside','vf-direction-side',el('h2','给编导的反馈'),label('改片方向',subject),
        label('时间范围',range),label('希望保留',lock),label('观看感受',notes),submit,
        button('打开剪辑时间轴',()=>setMode('edit'),'vf-button','film'),
        project && link('查看本曲 Skills',new URL('music-skills.html',actions.canvasUrl(project)).href,{glyph:'layers'}));
      shell.append(boardArea,aside);
      directionPanel = shell;
      return shell;
    }

    function canvasView() {
      if (!canvasPanel) {
        canvasFrame = el('iframe', '', 'vf-canvas-frame');
        canvasFrame.title = 'VibeFilming 工作流画布';
        canvasEmpty = el('p', '', 'vf-canvas-empty');
        canvasEmpty.setAttribute('role', 'status');
        canvasPanel = group('section', 'vf-canvas-view', canvasFrame, canvasEmpty);
      }
      const url = current.project && actions.canvasUrl(current.project);
      canvasFrame.hidden = !url;
      canvasEmpty.hidden = Boolean(url);
      if (url && canvasFrame.src !== url) canvasFrame.src = url;
      if (!url) {
        canvasFrame.removeAttribute('src');
        canvasEmpty.textContent = current.project === undefined
          ? '正在连接工作流画布…' : '打开或创建一个项目后可使用工作流画布。';
      }
      return canvasPanel;
    }

    function projectNotes() {
      const title = el('h2', '作品资料');
      title.id = 'vf-notes-title';
      const body = el('div', null, 'vf-notes-body');
      const dialog = group('dialog', 'vf-notes-dialog',
        group('header', null, title, button('关闭', () => dialog.close())), body);
      dialog.setAttribute('aria-labelledby', title.id);
      document.body.append(dialog);
      actions.notesButton.setAttribute('aria-haspopup', 'dialog');

      async function openDocument(label, url, rich) {
        title.textContent = label;
        if (rich) {
          const frame = el('iframe');
          frame.title = label;
          frame.setAttribute('sandbox', '');
          frame.src = url;
          body.replaceChildren(frame);
          return;
        }
        const text = el('pre', '正在读取…');
        body.replaceChildren(text);
        try {
          const response = await fetch(url);
          if (!response.ok) throw new Error();
          text.textContent = await response.text();
        } catch (_) {
          text.textContent = '无法读取此资料。';
        }
      }

      async function loadCredits(section, url) {
        try {
          const response = await fetch(url);
          if (!response.ok) return;
          const credits = await response.json();
          const entries = rows => Array.isArray(rows) ? rows.filter(Boolean) : [];
          for (const [name, rows] of [
            ['采用的动态素材', entries(credits.films)],
            ['配乐', credits.soundtrack && [credits.soundtrack]],
            ['制作素材和工具', [...entries(credits.assets), ...entries(credits.runtime)]],
          ]) {
            if (!Array.isArray(rows) || !rows.length) continue;
            const items = rows.map(row => {
              const label = row.title || row.name;
              if (!label) return null;
              const url = row.url || row.source_url;
              const source = /^https?:\/\//i.test(url || '') ? el('a', label) : el('strong', label);
              if (source.tagName === 'A') {
                source.href = url;
                source.target = '_blank';
                source.rel = 'noopener noreferrer';
              }
              const author = row.creator || entries(row.original_artists).join('、');
              const credit = [author, row.remixer && row.remixer + ' Remix', row.license].filter(Boolean);
              return group('li', null, source, credit.length ? el('span', ' · ' + credit.join(' · ')) : null);
            });
            section.append(el('h3', name), group('ul', null, ...items));
          }
        } catch (_) { /* The full attribution is still available as a document. */ }
      }

      actions.notesButton.onclick = () => {
        title.textContent = '作品资料';
        const film = current.film || {};
        const artifacts = current.artifacts || {};
        const credits = base(artifacts['素材署名']);
        const files = [
          ['整体架构', actions.apiUrl('vf2-architecture.html'), true],
          ['剧本', base(artifacts['剧本'])],
          ['导演计划', base(artifacts['导演计划'])],
          ['完整署名', credits],
          ['制作方法', actions.apiUrl('vf2-narrative-mv.md')],
          ['歌词复核', base(artifacts['歌词复核记录'])],
          ['动作对点', base(artifacts['动作对点记录'])],
          ['接镜逐帧验收', base(artifacts['接镜逐帧验收'])],
        ];
        const facts = [film.frames && seconds(film.frames / film.fps), shots().length && shots().length + ' 个镜头',
          data().captions?.length && data().captions.length + ' 条字幕'].filter(Boolean);
        const section = group('div', 'vf-show-notes', el('h3', current.title || '未打开项目'),
          facts.length && el('p', facts.join(' · ')),
          group('div', 'vf-artifacts', ...files.map(([label, url, rich]) =>
            url && button(label, () => openDocument(label, url, rich)))));
        body.replaceChildren(section);
        dialog.showModal();
        if (credits) loadCredits(section, credits);
      };
    }

    function delivery() {
      const film = current.film || {};
      const actionsList = group('div', 'vf-delivery-links',
        link('下载成片 MP4', base(film.media), {download: true, glyph: 'download'}),
        film.is_current && data().captions?.length && link('下载歌词 SRT', base('captions.srt'), {download: true, glyph: 'text'}),
        film.is_current && link('离线 HTML + ZIP', base('offline.zip'), {download: true, glyph: 'download'}));
      return group('section', 'vf-document',
        group('header', 'vf-doc-heading', el('h1', '成片交付'), badge(film.status)),
        group('article', 'vf-work-detail vf-delivery',
          el('h2', current.title || '未打开项目'),
          !film.media && el('p', '成片合成完成后，可在此导出。'),
          film.media && !film.is_current && el('p', '当前可播放上一版。重新合成后可导出新版本和字幕。', 'vf-warning'),
          film.media && button('返回成片预览', () => setMode('edit'), 'vf-button', 'play'),
          actionsList,
          film.media && group('dl', 'vf-fields', info('长度', tc(film.frames, film.fps)), info('帧率', film.fps + ' fps'),
            info('音轨', film.audio ? '有音轨' : '静音')),
          film.lyric_review && el('p', `新增 ${film.lyric_review.added} 个高亮 · 共 ${film.lyric_review.total} 个 · ${film.lyric_review.unhighlighted_suggestions} 处保留普通字幕`),
          film.comparison && link('播放前后对比', base(film.comparison), {glyph: 'play'}),
          film.findings && group('div', 'vf-review-note', el('h3', '审片记录'), el('p', film.findings)),
          ...(film.remaining || []).map(note => el('p', note, 'vf-warning')),
          group('div', 'vf-artifacts', artifact('成片时间轴'), artifact('验收记录'), artifact('素材署名'),
            artifact('歌词复核记录'), artifact('未采用歌词复核'), artifact('歌词识别候选'),
            artifact('动作对点记录'), artifact('动作逐帧对照图'), artifact('接镜逐帧验收'), artifact('交付清单'))));
    }

    function render() {
      const retainedFocus = root.contains(document.activeElement) && document.activeElement.getAttribute('aria-label');
      resizeObserver?.disconnect();
      head = readout = transport = inspectorBody = detailControls = wave = rulerSeek = null;
      markers = [];
      const modes = [['edit', '剪辑', 'layout'], ['workflow', '流程', 'workflow']];
      if (actions.canvasUrl) modes.unshift(['direction','导演总览','workflow']);
      if (actions.canvasUrl) modes.push(['canvas', '画布', 'layers']);
      actions.modes.replaceChildren(...modes.map(([id, label, glyph]) => tab(label, id === mode, () => setMode(id), glyph)));
      actions.exportButton.setAttribute('aria-pressed', String(mode === 'delivery'));
      const view = mode === 'direction' ? directionView() : mode === 'edit' ? editor() : mode === 'workflow' ? workflow()
        : mode === 'canvas' ? canvasView() : delivery();
      if (root.firstElementChild !== view) root.replaceChildren(view);
      if (retainedFocus) {
        root.querySelector('[aria-label="' + CSS.escape(retainedFocus) + '"]')?.focus({preventScroll: true});
      }
      sync();
      loadWave();
    }

    function update(next) {
      next = next || {};
      const nextSignature = JSON.stringify(next);
      if (signature === nextSignature) return;
      if (next.project !== current.project) {
        closeSource();
        player?.pause();
        player = null;
        query = '';
        zoom = 100;
        playFrame = 0;
        if (mode !== 'canvas' && mode !== 'direction') mode = 'edit';
        binTab = 'shots';
        inspectorTab = 'shot';
        phase = 'input';
      }
      current = next;
      if (!selected()) selectedId = shots()[0]?.id;
      signature = nextSignature;
      render();
    }

    if (actions.notesButton) projectNotes();
    actions.exportButton.onclick = () => setMode(mode === 'delivery' ? 'edit' : 'delivery');
    document.addEventListener('keydown', event => {
      const target = event.target;
      if (root.hidden || mode !== 'edit' || event.metaKey || event.ctrlKey || event.altKey ||
          target.closest?.('input,textarea,a,summary,dialog,[contenteditable],#director-drawer') ||
          target.closest?.('button:not([data-shot])')) return;
      if (event.code === 'Space' && player) {
        event.preventDefault();
        togglePlayback();
      } else if (['ArrowLeft', 'ArrowRight'].includes(event.key) && frames()) {
        event.preventDefault();
        player?.pause();
        seek(playFrame + (event.key === 'ArrowLeft' ? -1 : 1), {insideFrame: true});
      }
    });
    update({});
    return {
      update,
      inspectFrame(frame) {
        if (!canSeek() || !Number.isInteger(frame) || frame < 0 || frame >= frames()) return;
        player.pause();
        const shot = shots().find(row => row.start <= frame && frame < row.end);
        if (shot) selectShot(shot.id, false);
        seek(frame, {insideFrame: true});
      },
      setDetails(next) {
        detailAvailability = next;
        updateDetails();
      },
    };
  }

  window.VF2Studio = {create};
})();
