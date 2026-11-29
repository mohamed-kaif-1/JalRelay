/**
 * Canonical 16-bit PCM WAV encoding for microphone recordings.
 */

function writeString(view, offset, str) {
  for (let i = 0; i < str.length; i++) {
    view.setUint8(offset + i, str.charCodeAt(i));
  }
}

export function encodePcmToWav(chunks, sampleRate) {
  let length = 0;
  for (const c of chunks) length += c.length;
  const merged = new Float32Array(length);
  let offset = 0;
  for (const c of chunks) {
    merged.set(c, offset);
    offset += c.length;
  }
  const buffer = new ArrayBuffer(44 + length * 2);
  const view = new DataView(buffer);

  writeString(view, 0, "RIFF");
  view.setUint32(4, 36 + length * 2, true);
  writeString(view, 8, "WAVE");
  writeString(view, 12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // Mono channel
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // byte rate (sampleRate * 1 channel * 2 bytes)
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  writeString(view, 36, "data");
  view.setUint32(40, length * 2, true);

  let pcmOffset = 44;
  for (let i = 0; i < length; i++) {
    const s = Math.max(-1, Math.min(1, merged[i]));
    view.setInt16(pcmOffset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    pcmOffset += 2;
  }
  return new Blob([buffer], { type: "audio/wav" });
}

export async function convertBlobToWav(blob, audioCtx) {
  if (blob.type.startsWith("audio/wav")) return blob;
  if (!audioCtx || typeof audioCtx.decodeAudioData !== "function") return blob;
  try {
    const arrayBuffer = await blob.arrayBuffer();
    const audioBuffer = await audioCtx.decodeAudioData(arrayBuffer);
    const channelData = audioBuffer.getChannelData(0);
    return encodePcmToWav([channelData], audioBuffer.sampleRate);
  } catch {
    return blob;
  }
}
