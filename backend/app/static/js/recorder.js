import { convertBlobToWav, encodePcmToWav } from "./wav.js";

const MAX_SECONDS = 25;
const MAX_BYTES = 5 * 1024 * 1024;
const PREFERRED_MIMES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/mp4",
];

export function detectSupportedMime() {
  if (typeof MediaRecorder === "undefined") return null;
  if (typeof MediaRecorder.isTypeSupported !== "function") return "audio/webm";
  for (const mime of PREFERRED_MIMES) {
    if (MediaRecorder.isTypeSupported(mime)) return mime;
  }
  return "";
}

export function createRecorderController({ onTick, onMaxReached, onStatus, onAudioData }) {
  let stream = null;
  let recorder = null;
  let chunks = [];
  let timerId = null;
  let seconds = 0;
  let cancelled = false;
  let activeMime = "audio/webm";
  let audioCtx = null;
  let analyser = null;
  let sourceNode = null;
  let pcmProcessor = null;
  let pcmChunks = [];
  let recordingSampleRate = 16000;

  function teardownAnalyser() {
    try {
      if (pcmProcessor) {
        pcmProcessor.disconnect();
      }
      sourceNode?.disconnect();
    } catch {
      // Ignore disconnect errors during teardown
    }
    pcmProcessor = null;
    sourceNode = null;
    analyser = null;
    if (audioCtx) {
      const ctxToClose = audioCtx;
      audioCtx = null;
      try {
        if (typeof ctxToClose.close === "function") {
          ctxToClose.close().catch(() => {});
        }
      } catch {
        // Ignore AudioContext close errors
      }
    }
    onAudioData?.(null);
  }

  function setupAnalyser(mediaStream) {
    teardownAnalyser();
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx || !mediaStream) return;
      audioCtx = new AudioCtx();
      if (audioCtx.state === "suspended" && typeof audioCtx.resume === "function") {
        audioCtx.resume().catch(() => {});
      }
      recordingSampleRate = audioCtx.sampleRate || 16000;
      sourceNode = audioCtx.createMediaStreamSource(mediaStream);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.8;
      sourceNode.connect(analyser);

      if (typeof audioCtx.createScriptProcessor === "function") {
        pcmProcessor = audioCtx.createScriptProcessor(4096, 1, 1);
        pcmChunks = [];
        pcmProcessor.onaudioprocess = (e) => {
          if (!recorder || recorder.state !== "recording") return;
          const input = e.inputBuffer.getChannelData(0);
          pcmChunks.push(new Float32Array(input));
        };
        sourceNode.connect(pcmProcessor);
        pcmProcessor.connect(audioCtx.destination);
      }

      onAudioData?.(analyser);
    } catch {
      teardownAnalyser();
    }
  }

  function cleanupStream() {
    if (timerId) {
      window.clearInterval(timerId);
      timerId = null;
    }
    teardownAnalyser();
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    recorder = null;
  }

  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      cleanupStream();
      throw new Error("MIC_UNSUPPORTED");
    }
    const mime = detectSupportedMime();
    if (mime === null) {
      cleanupStream();
      throw new Error("MIC_UNSUPPORTED");
    }

    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      cleanupStream();
      throw err;
    }

    setupAnalyser(stream);
    chunks = [];
    pcmChunks = [];
    cancelled = false;
    seconds = 0;
    const options = mime ? { mimeType: mime } : {};
    recorder = new MediaRecorder(stream, options);
    activeMime = recorder.mimeType || mime || "audio/webm";

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) chunks.push(ev.data);
    };

    recorder.start(250);
    onTick?.(0, MAX_SECONDS);
    onStatus?.("recording");

    timerId = window.setInterval(() => {
      seconds += 1;
      onTick?.(seconds, MAX_SECONDS);
      if (seconds >= MAX_SECONDS) {
        onMaxReached?.();
      }
    }, 1000);
  }

  function stop() {
    return new Promise((resolve, reject) => {
      if (!recorder || recorder.state === "inactive") {
        cleanupStream();
        resolve(null);
        return;
      }
      recorder.onstop = async () => {
        const rawBlob = new Blob(chunks, { type: activeMime });
        const capturedPcm = pcmChunks;
        const sRate = recordingSampleRate;
        const currentCtx = audioCtx;
        chunks = [];
        pcmChunks = [];
        cleanupStream();
        if (cancelled) {
          resolve(null);
          return;
        }
        let finalBlob = null;
        let finalMime = "audio/wav";
        if (capturedPcm.length > 0 && sRate) {
          finalBlob = encodePcmToWav(capturedPcm, sRate);
        } else if (rawBlob.size > 0) {
          finalBlob = await convertBlobToWav(rawBlob, currentCtx);
          finalMime = finalBlob.type || "audio/wav";
        }
        if (!finalBlob || finalBlob.size === 0) {
          resolve(null);
          return;
        }
        if (finalBlob.size > MAX_BYTES) {
          reject(new Error("AUDIO_TOO_LARGE"));
          return;
        }
        resolve({ blob: finalBlob, mimeType: finalMime, seconds });
      };
      recorder.stop();
    });
  }

  function cancel() {
    cancelled = true;
    chunks = [];
    pcmChunks = [];
    if (recorder && recorder.state !== "inactive") {
      try {
        recorder.stop();
      } catch {
        cleanupStream();
      }
    } else {
      cleanupStream();
    }
    onTick?.(0, MAX_SECONDS);
    onStatus?.("idle");
  }

  function isRecording() {
    return Boolean(recorder && recorder.state === "recording");
  }

  function getAnalyser() {
    return analyser;
  }

  return { start, stop, cancel, isRecording, getAnalyser };
}
