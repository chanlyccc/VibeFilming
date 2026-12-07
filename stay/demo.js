(async () => {
  const root = document.querySelector('#vf2-workbench');
  try {
    const response = await fetch('snapshot.json');
    if (!response.ok) throw new Error('Project data unavailable');
    const state = await response.json();
    const prefix = '/api/workbench/' + encodeURIComponent(state.project) + '/';
    const documents = {
      'vf2-architecture.html': '../architecture.html',
      'vf2-narrative-mv.md': '../making.md',
      'offline.zip': 'https://github.com/chanlyccc/VibeFilming/releases/download/showcase-v1/STAY-Halo-offline.zip',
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
    const video = root.querySelector('video.vf-video');
    if (video) video.poster = 'poster.jpg';
    const frame = new URLSearchParams(location.search).get('frame');
    if (video && frame !== null && /^\d+$/.test(frame)) {
      const inspect = () => studio.inspectFrame(Number(frame));
      if (video.readyState >= HTMLMediaElement.HAVE_METADATA) inspect();
      else video.addEventListener('loadedmetadata', inspect, {once: true});
    }
  } catch (error) {
    const link = document.createElement('a');
    link.href = 'screening.html';
    link.textContent = '打开备用放映页';
    root.replaceChildren(link);
    console.error(error);
  }
})();
