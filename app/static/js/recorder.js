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

export function createRecorderController({ onTick, onMaxReached, onStatus }) {
  let stream = null;
  let recorder = null;
  let chunks = [];
  let timerId = null;
  let seconds = 0;
  let cancelled = false;
  let activeMime = "audio/webm";

  function cleanupStream() {
    if (timerId) {
      window.clearInterval(timerId);
      timerId = null;
    }
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    recorder = null;
  }

  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      throw new Error("MIC_UNSUPPORTED");
    }
    const mime = detectSupportedMime();
    if (mime === null) throw new Error("MIC_UNSUPPORTED");

    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    chunks = [];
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
      recorder.onstop = () => {
        const blob = new Blob(chunks, { type: activeMime });
        chunks = [];
        cleanupStream();
        if (cancelled) {
          resolve(null);
          return;
        }
        if (blob.size > MAX_BYTES) {
          reject(new Error("AUDIO_TOO_LARGE"));
          return;
        }
        resolve({ blob, mimeType: activeMime, seconds });
      };
      recorder.stop();
    });
  }

  function cancel() {
    cancelled = true;
    chunks = [];
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    } else {
      cleanupStream();
    }
    onTick?.(0, MAX_SECONDS);
    onStatus?.("idle");
  }

  function isRecording() {
    return Boolean(recorder && recorder.state === "recording");
  }

  return { start, stop, cancel, isRecording };
}
