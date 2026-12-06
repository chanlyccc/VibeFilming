// Evaluate a scene at any local frame, including during a seek or a re-render.
window.vf2CreateMusicClock = function (data, start, fps) {
  const progressAt = (span, frame) => Math.max(0, Math.min(1,
    (frame - span.start_frame) / (span.end_frame - span.start_frame)));

  function signalAt(events = [], frame, active, decay) {
    const index = active ? events.findLastIndex(event => event.frame <= frame) : -1;
    const previous = events[index] || null;
    const next = active ? events[index + 1] : null;
    const elapsed = previous ? frame - previous.frame : null;
    return {
      hit: elapsed === 0,
      pulse: previous ? (previous.strength ?? 1) * Math.exp(-elapsed / (fps * decay)) : 0,
      phase: previous && next ? elapsed / (next.frame - previous.frame) : null,
      previous,
    };
  }

  return function (localFrame) {
    const frame = start + localFrame;
    const active = data.audio_start_frame <= frame && frame < data.audio_end_frame;
    const currentLine = active && data.lyrics.findLast(line =>
      line.start_frame <= frame && frame < line.end_frame);
    const actions = Object.fromEntries(data.actions.map(action => [action.id, {
      ...action,
      hit: action.frame === frame,
      elapsedFrames: frame - action.frame,
    }]));
    return {
      frame,
      active,
      sourceTime: active ? data.source_start_s + (frame - data.audio_start_frame) / fps : null,
      beat: signalAt(data.signals.beat, frame, active, .12),
      downbeat: signalAt(data.signals.downbeat, frame, active, .2),
      onset: signalAt(data.signals.onset, frame, active, .07),
      kick: signalAt(data.signals.kick, frame, active, .12),
      snare: signalAt(data.signals.snare, frame, active, .09),
      hat: signalAt(data.signals.hat, frame, active, .05),
      vocal: signalAt(data.signals.vocal, frame, active, .13),
      lyric: currentLine ? {
        ...currentLine,
        progress: progressAt(currentLine, frame),
        words: currentLine.words.map(word => ({
          ...word,
          active: word.start_frame <= frame && frame < word.end_frame,
          progress: progressAt(word, frame),
        })),
      } : null,
      actions,
    };
  };
};
