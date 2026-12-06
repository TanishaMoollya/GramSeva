'use client';

import React, { useState, useRef, useEffect } from 'react';
import { Mic, Square, Loader2, Languages } from 'lucide-react';
import { transcribeAudio } from '@/lib/api';
import { useLanguage } from '@/i18n/LanguageContext';

interface VoiceTranscriptionPayload {
  originalTranscript: string;
  englishTranslation: string;
  detectedLanguage: 'kn' | 'en';
  suggestedCategory?: string | null;
}

interface VoiceInputButtonProps {
  onTranscribed: (payload: VoiceTranscriptionPayload) => void;
  onError?: (message: string) => void;
}

export default function VoiceInputButton({ onTranscribed, onError }: VoiceInputButtonProps) {
  const { lang, t } = useLanguage();
  const [speechLang, setSpeechLang] = useState<'auto' | 'kn' | 'en'>(lang === 'KN' ? 'kn' : 'auto');
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [seconds, setSeconds] = useState(0);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const recognitionRef = useRef<any>(null);
  const browserTranscriptRef = useRef<string>('');
  const timerRef = useRef<NodeJS.Timeout | null>(null);

  useEffect(() => {
    setSpeechLang(lang === 'KN' ? 'kn' : 'auto');
  }, [lang]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      streamRef.current?.getTracks().forEach((tr) => tr.stop());
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore
      }
    };
  }, []);

  const startRecording = async () => {
    if (isRecording || isProcessing) return;
    browserTranscriptRef.current = '';

    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      onError?.('Microphone access is not supported in this browser.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];

      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : '';

      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      // Also start browser SpeechRecognition in parallel as backup transcript
      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (SpeechRecognition) {
        try {
          const rec = new SpeechRecognition();
          rec.lang = speechLang === 'kn' ? 'kn-IN' : speechLang === 'en' ? 'en-IN' : lang === 'KN' ? 'kn-IN' : 'en-IN';
          rec.continuous = true;
          rec.interimResults = false;
          rec.onresult = (event: any) => {
            let combined = '';
            for (let i = 0; i < event.results.length; i++) {
              combined += event.results[i][0].transcript + ' ';
            }
            browserTranscriptRef.current = combined.trim();
          };
          rec.onerror = () => {
            // Silently rely on server Whisper/Gemini STT
          };
          rec.start();
          recognitionRef.current = rec;
        } catch {
          // ignore
        }
      }

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) {
          chunksRef.current.push(e.data);
        }
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        if (timerRef.current) clearInterval(timerRef.current);
        try {
          recognitionRef.current?.stop();
        } catch {
          // ignore
        }

        const audioBlob = new Blob(chunksRef.current, { type: mimeType || 'audio/webm' });
        setIsRecording(false);
        setIsProcessing(true);

        try {
          const result = await transcribeAudio(audioBlob, speechLang, true);
          if (result.success && result.original_transcript) {
            onTranscribed({
              originalTranscript: result.original_transcript,
              englishTranslation: result.english_translation || result.original_transcript,
              detectedLanguage: result.detected_language === 'kn' ? 'kn' : 'en',
              suggestedCategory: result.extracted_category,
            });
          } else if (browserTranscriptRef.current.trim()) {
            const fallbackText = browserTranscriptRef.current.trim();
            const isKn = /[\u0C80-\u0CFF]/.test(fallbackText);
            onTranscribed({
              originalTranscript: fallbackText,
              englishTranslation: fallbackText,
              detectedLanguage: isKn ? 'kn' : 'en',
            });
          } else {
            onError?.(result.message || 'Could not detect clear speech. Please try again.');
          }
        } catch (err: any) {
          if (browserTranscriptRef.current.trim()) {
            const fallbackText = browserTranscriptRef.current.trim();
            const isKn = /[\u0C80-\u0CFF]/.test(fallbackText);
            onTranscribed({
              originalTranscript: fallbackText,
              englishTranslation: fallbackText,
              detectedLanguage: isKn ? 'kn' : 'en',
            });
          } else {
            onError?.(err.message || 'Voice transcription failed. Please type or try again.');
          }
        } finally {
          setIsProcessing(false);
          setSeconds(0);
        }
      };

      recorder.start(250);
      setIsRecording(true);
      setSeconds(0);
      timerRef.current = setInterval(() => {
        setSeconds((s) => s + 1);
      }, 1000);
    } catch (err: any) {
      onError?.('Microphone permission denied or unavailable: ' + (err.message || 'Check browser settings'));
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
  };

  const formatDuration = (sec: number) => {
    const mins = Math.floor(sec / 60);
    const rem = sec % 60;
    return `${mins}:${rem < 10 ? '0' : ''}${rem}`;
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="inline-flex items-center gap-1 bg-slate-100 rounded-lg px-2 py-1 border border-slate-200">
        <Languages className="w-3 h-3 text-slate-500" />
        <select
          value={speechLang}
          onChange={(e) => setSpeechLang(e.target.value as 'auto' | 'kn' | 'en')}
          disabled={isRecording || isProcessing}
          aria-label="Voice input language"
          className="bg-transparent text-[11px] font-semibold text-slate-700 outline-none cursor-pointer"
        >
          <option value="auto">{t('voiceLangAuto')}</option>
          <option value="kn">{t('voiceLangKn')}</option>
          <option value="en">{t('voiceLangEn')}</option>
        </select>
      </div>

      {isProcessing ? (
        <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-50 text-gov-primary border border-blue-200 text-xs font-bold">
          <Loader2 className="w-3.5 h-3.5 animate-spin" />
          <span>{t('voiceTranscribing')}</span>
        </span>
      ) : isRecording ? (
        <button
          type="button"
          onClick={stopRecording}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-bold shadow-sm animate-pulse transition"
        >
          <Square className="w-3 h-3 fill-white" />
          <span>{t('voiceListening')} ({formatDuration(seconds)})</span>
        </button>
      ) : (
        <button
          type="button"
          onClick={startRecording}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm transition"
          title="Speak your complaint in Kannada or English"
        >
          <Mic className="w-3.5 h-3.5" />
          <span>{t('voiceSpeak')}</span>
        </button>
      )}
    </div>
  );
}
