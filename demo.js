(async () => {
  const root = document.querySelector('#vf2-workbench');
  try {
    const response = await fetch('snapshot.json');
    if (!response.ok) throw new Error('Project data unavailable');
    const state = await response.json();
    const prefix = '/api/workbench/' + encodeURIComponent(state.project) + '/';
    const documents = {
      'vf2-architecture.html': 'architecture.html',
      'vf2-narrative-mv.md': 'making.md',
      'offline.zip': 'https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/phase-01-offline.zip',
      'captions.srt': 'captions.srt',
    };
    const studio = window.VF2Studio.create(root, {
      modes: document.querySelector('#vf-modes'),
      notesButton: document.querySelector('#notes'),
      exportButton: document.querySelector('#delivery'),
      apiUrl(path) {
        const relative = path.startsWith(prefix) ? path.slice(prefix.length) : path;
        return documents[relative] || 'project/' + relative;
      },
      resume() {},
    });
    studio.update(state);
    // Open on the start of the second drop. The user controls playback and audio.
    const video = root.querySelector('video.vf-video');
    const drop = state.plan.shots.find(shot => shot.start === 45 * state.plan.fps);
    if (video && drop) {
      const cue = () => {
        root.querySelector('[data-shot="' + CSS.escape(drop.id) + '"]')?.click();
        video.currentTime = Math.min(45.62, video.duration);
      };
      if (video.readyState >= 1) cue();
      else video.addEventListener('loadedmetadata', cue, {once:true});
    }
  } catch (error) {
    const link = document.createElement('a');
    link.href = 'screening.html';
    link.textContent = '打开备用放映页';
    root.replaceChildren(link);
    console.error(error);
  }
})();
