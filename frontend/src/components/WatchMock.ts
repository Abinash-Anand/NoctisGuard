import { useEffect, useRef, useState } from "react";
import { useStore } from "../store/useStore";
export function useWatchFeedback(sound: boolean, paused: boolean) {
  const { voice, voiceSeq, vibration, vibrationSeq, state } = useStore();
  const utterance = useRef<SpeechSynthesisUtterance | null>(null);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]),
    [voiceStatus, setVoiceStatus] = useState("Voice ready");
  const cancelSpeech = () => {
    utterance.current = null;
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  };
  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const synth = window.speechSynthesis,
      load = () => setVoices(synth.getVoices());
    load();
    synth.addEventListener("voiceschanged", load);
    return () => {
      synth.removeEventListener("voiceschanged", load);
      cancelSpeech();
    };
  }, []);
  const selected = voices.find(
    (v) => v.localService && /^en(?:-|$)/i.test(v.lang),
  );
  useEffect(() => {
    if (!sound || paused || !voice) cancelSpeech();
  }, [sound, paused, voice]);
  useEffect(() => {
    if (!sound || paused || !voice) return;
    if (!selected || !("speechSynthesis" in window)) {
      setVoiceStatus("Local voice unavailable");
      return;
    }
    const synth = window.speechSynthesis;
    if (synth.speaking || synth.pending) return;
    const u = new SpeechSynthesisUtterance(voice);
    utterance.current = u;
    u.voice = selected;
    u.lang = selected.lang;
    u.rate = 0.85;
    u.pitch = 0.9;
    setVoiceStatus("Starting voice");
    u.onstart = () => {
      if (utterance.current === u) setVoiceStatus("Speaking");
    };
    u.onend = () => {
      if (utterance.current === u) setVoiceStatus("Guidance spoken");
    };
    u.onerror = () => {
      if (utterance.current === u) setVoiceStatus("Voice unavailable");
    };
    synth.cancel();
    synth.resume();
    synth.speak(u);
  }, [sound, paused, voice, voiceSeq, selected]);
  const vibrating = !paused && !!state?.promptOpen && vibration.length > 0;
  useEffect(() => {
    if (!vibrating || !("vibrate" in navigator)) return;
    try {
      navigator.vibrate(vibration);
    } catch {}
    return () => {
      try {
        navigator.vibrate(0);
      } catch {}
    };
  }, [vibrating, vibrationSeq]);
  return { voiceStatus, vibrating, cancelSpeech };
}
