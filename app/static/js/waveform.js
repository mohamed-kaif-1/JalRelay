const INK_COLOR = "#18181B";
const VERMILION_COLOR = "#E11D48";
const INDIGO_COLOR = "#3730A3";

function isReducedMotion() {
  return Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
}

export function createWaveformController(canvasEl) {
  if (!canvasEl || typeof canvasEl.getContext !== "function") {
    return {
      setMode() {},
      updateFromAnalyser() {},
      drawIdle() {},
      destroy() {},
    };
  }

  const ctx = canvasEl.getContext("2d");
  let mode = "idle";
  let rafId = null;
  let analyserRef = null;
  let timeData = null;

  function syncSize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvasEl.getBoundingClientRect();
    const w = Math.max(Math.round(rect.width || canvasEl.width || 300), 1);
    const h = Math.max(Math.round(rect.height || canvasEl.height || 56), 1);
    if (canvasEl.width !== w * dpr || canvasEl.height !== h * dpr) {
      canvasEl.width = w * dpr;
      canvasEl.height = h * dpr;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { w, h };
  }

  function stopLoop() {
    if (rafId !== null) {
      window.cancelAnimationFrame(rafId);
      rafId = null;
    }
  }

  function drawBaseline(w, h, alpha = 0.28) {
    const midY = h / 2;
    ctx.save();
    ctx.strokeStyle = INK_COLOR;
    ctx.globalAlpha = alpha;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(0, midY);
    ctx.lineTo(w, midY);
    ctx.stroke();
    ctx.restore();
  }

  function drawIdle() {
    if (!ctx) return;
    const { w, h } = syncSize();
    ctx.clearRect(0, 0, w, h);
    drawBaseline(w, h, 0.32);
  }

  function drawStaticBar(color, ratio) {
    if (!ctx) return;
    const { w, h } = syncSize();
    ctx.clearRect(0, 0, w, h);
    drawBaseline(w, h, 0.2);
    const barW = Math.max(24, w * ratio);
    const barH = 4;
    ctx.fillStyle = color;
    ctx.fillRect((w - barW) / 2, (h - barH) / 2, barW, barH);
  }

  function drawRecordingFrame(ts) {
    if (!ctx) return;
    const { w, h } = syncSize();
    const midY = h / 2;
    ctx.clearRect(0, 0, w, h);
    drawBaseline(w, h, 0.2);

    ctx.save();
    ctx.strokeStyle = VERMILION_COLOR;
    ctx.lineWidth = 2;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();

    let drewLive = false;
    if (analyserRef && typeof analyserRef.getByteTimeDomainData === "function") {
      try {
        if (!timeData || timeData.length !== analyserRef.fftSize) {
          timeData = new Uint8Array(analyserRef.fftSize);
        }
        analyserRef.getByteTimeDomainData(timeData);
        const step = w / (timeData.length - 1);
        for (let i = 0; i < timeData.length; i += 1) {
          const norm = (timeData[i] - 128) / 128;
          const y = midY + norm * (h * 0.42);
          const x = i * step;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        drewLive = true;
      } catch {
        drewLive = false;
      }
    }

    if (!drewLive) {
      const phase = (ts || 0) * 0.0055;
      const amp = h * 0.14;
      const points = 48;
      for (let i = 0; i <= points; i += 1) {
        const t = i / points;
        const env = Math.sin(t * Math.PI);
        const y = midY + Math.sin(t * Math.PI * 4 + phase) * amp * env;
        const x = t * w;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
    }

    ctx.stroke();
    ctx.restore();
  }

  function drawProcessingFrame(ts) {
    if (!ctx) return;
    const { w, h } = syncSize();
    const midY = h / 2;
    ctx.clearRect(0, 0, w, h);
    drawBaseline(w, h, 0.18);

    const pulseW = Math.max(44, w * 0.28);
    const travel = w - pulseW;
    const progress = ((Math.sin((ts || 0) * 0.004) + 1) / 2) * travel;

    ctx.save();
    ctx.strokeStyle = INDIGO_COLOR;
    ctx.lineWidth = 3;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(progress, midY);
    ctx.lineTo(progress + pulseW, midY);
    ctx.stroke();
    ctx.restore();
  }

  function loop(ts) {
    if (mode === "recording") {
      drawRecordingFrame(ts);
      rafId = window.requestAnimationFrame(loop);
    } else if (mode === "processing") {
      drawProcessingFrame(ts);
      rafId = window.requestAnimationFrame(loop);
    } else {
      stopLoop();
    }
  }

  function setMode(nextMode) {
    mode = nextMode || "idle";
    stopLoop();
    if (mode === "idle") {
      drawIdle();
      return;
    }
    if (isReducedMotion()) {
      drawStaticBar(mode === "processing" ? INDIGO_COLOR : VERMILION_COLOR, mode === "processing" ? 0.55 : 0.45);
      return;
    }
    rafId = window.requestAnimationFrame(loop);
  }

  function updateFromAnalyser(analyser) {
    analyserRef = analyser || null;
    if (mode === "recording" && !isReducedMotion() && rafId === null) {
      rafId = window.requestAnimationFrame(loop);
    }
  }

  function destroy() {
    stopLoop();
    analyserRef = null;
    timeData = null;
  }

  drawIdle();
  return { setMode, updateFromAnalyser, drawIdle, destroy };
}
