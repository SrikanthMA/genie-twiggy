import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Voice in and out.
 * Hearing: when the server has a Whisper-style transcriber set up (STT_BASE_URL), the browser records a clip, stops by
 * itself when you stop talking, and the server turns it into text. That works in every browser and handles Kannada,
 * Hindi and Hinglish well. Otherwise the browser's own speech recognition is used where it exists (Chrome, Edge).
 * Speaking: the browser's own voices. Audio is never stored.
 */
export type VoiceLang = "en-IN" | "hi-IN" | "kn-IN";
export const VOICE_LANGS: [VoiceLang, string][] = [["en-IN", "English"], ["hi-IN", "हिन्दी"], ["kn-IN", "ಕನ್ನಡ"]];
export type Engine = "server" | "browser";

const Recognition = typeof window === "undefined" ? undefined : ((window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition);
const canRecord = typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";

let status: Promise<boolean> | null = null;
const serverHears = () => (status ??= fetch("/api/voice/status").then((r) => (r.ok ? r.json() : {})).then((d: { transcription?: boolean }) => !!d.transcription).catch(() => false));

type Handlers = {
  onDone: (text: string) => void; // words heard
  onPartial?: (text: string) => void; // words so far, browser engine only
  onNothing?: () => void; // listened, heard no speech
  onError: (message: string) => void;
};

/** Record until the speaker goes quiet. Resolves with the clip, or null if nobody spoke. */
function recordClip(stopRef: { current: (() => void) | null }, onLevel: (n: number) => void): Promise<Blob | null> {
  return navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }).then((stream) => new Promise((resolve) => {
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"].find((t) => MediaRecorder.isTypeSupported?.(t)) ?? "";
    const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    const ctx = new AudioContext();
    const meter = ctx.createAnalyser();
    meter.fftSize = 1024;
    ctx.createMediaStreamSource(stream).connect(meter);
    const buf = new Float32Array(meter.fftSize);
    const parts: Blob[] = [];
    const began = performance.now();
    let heard = false, loudAt = began, quietFloor = 0.012;
    const tick = setInterval(() => {
      meter.getFloatTimeDomainData(buf);
      const rms = Math.sqrt(buf.reduce((a, v) => a + v * v, 0) / buf.length);
      onLevel(Math.min(1, rms * 12));
      const now = performance.now();
      if (now - began < 400) quietFloor = Math.max(quietFloor, rms * 1.8); // learn the room for the first moment
      if (rms > quietFloor * 1.6 + 0.008) { heard = true; loudAt = now; }
      if ((heard && now - loudAt > 1400) || (!heard && now - began > 7000) || now - began > 30000) finish();
    }, 100);
    const finish = () => { if (rec.state !== "inactive") rec.stop(); };
    stopRef.current = finish;
    rec.ondataavailable = (e) => e.data.size && parts.push(e.data);
    rec.onstop = () => {
      clearInterval(tick); stopRef.current = null; onLevel(0);
      stream.getTracks().forEach((t) => t.stop()); void ctx.close();
      resolve(heard && parts.length ? new Blob(parts, { type: rec.mimeType || "audio/webm" }) : null);
    };
    rec.start(250);
  }));
}

export function useVoice({ onDone, onPartial, onNothing, onError }: Handlers) {
  const [engine, setEngine] = useState<Engine | null>(Recognition ? "browser" : null);
  const [listening, setListening] = useState(false);
  const [working, setWorking] = useState(false); // turning a clip into words
  const [level, setLevel] = useState(0);
  const rec = useRef<any>(null);
  const stopClip = useRef<(() => void) | null>(null);
  const cb = useRef({ onDone, onPartial, onNothing, onError });
  cb.current = { onDone, onPartial, onNothing, onError };

  useEffect(() => { if (canRecord) void serverHears().then((ok) => ok && setEngine("server")); }, []);

  const start = useCallback((lang: VoiceLang) => {
    if (engine === "server") {
      setListening(true);
      recordClip(stopClip, setLevel).then(async (clip) => {
        setListening(false);
        if (!clip) { cb.current.onNothing?.(); return; }
        setWorking(true);
        const form = new FormData();
        form.append("audio", clip, `speech.${clip.type.includes("mp4") ? "m4a" : clip.type.includes("ogg") ? "ogg" : "webm"}`);
        if (lang !== "en-IN") form.append("language", lang.slice(0, 2)); // English stays automatic, so Hinglish comes through
        try {
          const r = await fetch("/api/voice/transcribe", { method: "POST", body: form });
          const d = await r.json().catch(() => null);
          if (!r.ok) throw new Error(d?.error?.message ?? "Voice didn't work this time. Type your message instead.");
          if (d.text?.trim()) cb.current.onDone(d.text.trim()); else cb.current.onNothing?.();
        } catch (e) { cb.current.onError((e as Error).message); }
        finally { setWorking(false); }
      }).catch(() => { setListening(false); cb.current.onError("Allow the microphone in your browser to talk to Genie."); });
      return;
    }
    const r = new Recognition();
    r.lang = lang; r.interimResults = true; r.continuous = false;
    let final = "";
    r.onresult = (e: any) => { const text = [...e.results].map((x: any) => x[0].transcript).join(""); if (e.results[e.results.length - 1].isFinal) final = text; cb.current.onPartial?.(text); };
    r.onerror = (e: any) => { if (e.error === "not-allowed") cb.current.onError("Allow the microphone in your browser to talk to Genie."); else if (e.error !== "aborted" && e.error !== "no-speech") cb.current.onError("Voice input stopped working. Type your message instead."); };
    r.onend = () => { setListening(false); if (final.trim()) cb.current.onDone(final.trim()); else cb.current.onNothing?.(); };
    rec.current = r;
    r.start();
    setListening(true);
  }, [engine]);

  const stop = useCallback(() => { stopClip.current?.(); rec.current?.stop(); }, []);
  useEffect(() => () => { stopClip.current?.(); rec.current?.abort(); }, []);
  return { supported: engine !== null, engine, listening, working, level, start, stop };
}

/** Read a reply aloud. Resolves when the voice has finished, so talk mode knows when to listen again. */
export function speak(text: string, language: string): Promise<void> {
  if (!("speechSynthesis" in window) || !text.trim()) return Promise.resolve();
  const lang = language === "kn" ? "kn-IN" : language === "hi" ? "hi-IN" : "en-IN";
  const say = new SpeechSynthesisUtterance(text.replace(/₹\s?([\d,]+)/g, language === "kn" ? "$1 ರೂಪಾಯಿ" : language === "hi" ? "$1 रुपये" : "$1 rupees"));
  say.lang = lang;
  const voice = speechSynthesis.getVoices().find((v) => v.lang.replace("_", "-") === lang);
  if (voice) say.voice = voice;
  speechSynthesis.cancel();
  return new Promise((resolve) => {
    const done = () => { clearTimeout(guard); resolve(); };
    // some browsers never fire "end" for long text: give up after a generous reading time
    const guard = setTimeout(done, 4000 + text.length * 90);
    say.onend = done; say.onerror = done;
    speechSynthesis.speak(say);
  });
}
export const hush = () => "speechSynthesis" in window && speechSynthesis.cancel();
