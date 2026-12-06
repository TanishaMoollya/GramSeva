'use client';

import React, { useState, useEffect, useRef } from 'react';
import Link from 'next/link';
import {
  Send,
  RotateCcw,
  ExternalLink,
  Info,
  Smartphone,
  Mic,
  Square,
  Loader2,
  Languages,
  MapPin,
  CornerDownLeft,
} from 'lucide-react';
import { simulateWhatsApp, simulateWhatsAppVoice } from '@/lib/api';
import { useLanguage } from '@/i18n/LanguageContext';

interface InteractiveOption {
  id: string;
  title: string;
  kind?: string;
}

interface ChatMessage {
  id: string;
  sender: 'citizen' | 'bot';
  text: string;
  timestamp: string;
  trackingId?: string | null;
  isVoice?: boolean;
  isLocation?: boolean;
  interactiveOptions?: InteractiveOption[];
  allowLocationShare?: boolean;
}

export default function WhatsAppSimulatorPage() {
  const { lang, t } = useLanguage();
  const [phoneNumber] = useState('+919845123456');
  const [chatLang, setChatLang] = useState<'en' | 'kn'>(lang === 'KN' ? 'kn' : 'en');
  const [inputText, setInputText] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [isRecordingVoice, setIsRecordingVoice] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);

  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'm1',
      sender: 'bot',
      text:
        lang === 'KN'
          ? '🙏 *ಗ್ರಾಮಸೇವಾ (GramSeva)* ಗೆ ಸ್ವಾಗತ!\nನಿಮ್ಮ ಗ್ರಾಮದ ಕುಂದುಕೊರತೆಗಳನ್ನು ತಿಳಿಸಲು ಮತ್ತು ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಲು ನಾವು ಇಲ್ಲಿದ್ದೇವೆ.\n\nಕೆಳಗಿನ ಆಯ್ಕೆಯನ್ನು ಒತ್ತಿ (ಅಥವಾ 🎙️ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ):'
          : '🙏 Welcome to *GramSeva*!\nYour digital Gram Panchayat grievance assistance service.\n\nPlease tap an option below (or send a 🎙️ Voice Note):',
      timestamp: 'Just now',
      interactiveOptions:
        lang === 'KN'
          ? [
              { id: 'CMD_REGISTER', title: 'ದೂರು ದಾಖಲಿಸಿ' },
              { id: 'CMD_TRACK', title: 'ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಿ' },
              { id: 'CMD_LANG_EN', title: 'English' },
              { id: 'CMD_HELP', title: 'ಸಹಾಯ (Help)' },
              { id: 'CMD_RESET', title: 'ರೀಸೆಟ್ (Reset)' },
            ]
          : [
              { id: 'CMD_REGISTER', title: 'Register a complaint' },
              { id: 'CMD_TRACK', title: 'Track a complaint' },
              { id: 'CMD_LANG_KN', title: 'ಕನ್ನಡ (Kannada)' },
              { id: 'CMD_HELP', title: 'Help & Guide' },
              { id: 'CMD_RESET', title: 'Reset Chat' },
            ],
    },
  ]);
  const [currentStep, setCurrentStep] = useState('WELCOME');

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const voiceChunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<NodeJS.Timeout | null>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, []);

  const handleSendMessage = async (customText?: string, displayLabel?: string, forceLang?: 'en' | 'kn') => {
    const textToSend = (customText ?? inputText).trim();
    if (!textToSend || isSending) return;

    setInputText('');
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      sender: 'citizen',
      text: displayLabel || textToSend,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, userMsg]);
    setIsSending(true);

    try {
      const res = await simulateWhatsApp({
        phone_number: phoneNumber,
        message_text: textToSend,
        language: forceLang,
      });

      setCurrentStep(res.current_step);
      if (res.language === 'kn' || res.language === 'en') {
        setChatLang(res.language);
      }

      const botMsg: ChatMessage = {
        id: `b-${Date.now()}`,
        sender: 'bot',
        text: res.bot_reply,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        trackingId: res.tracking_id,
        interactiveOptions: res.interactive_options || undefined,
        allowLocationShare: res.allow_location_share || false,
      };

      setMessages((prev) => [...prev, botMsg]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          sender: 'bot',
          text: '⚠️ Network error communicating with GramSeva WhatsApp service.',
          timestamp: 'Just now',
        },
      ]);
    } finally {
      setIsSending(false);
    }
  };

  const handleShareWhatsAppLocation = async () => {
    if (isSending) return;

    const sendCoords = async (lat: number, lng: number, locName?: string) => {
      setMessages((prev) => [
        ...prev,
        {
          id: `ul-${Date.now()}`,
          sender: 'citizen',
          text: `📍 Shared Location Pin (${lat.toFixed(5)}, ${lng.toFixed(5)})`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          isLocation: true,
        },
      ]);
      setIsSending(true);
      try {
        const res = await simulateWhatsApp({
          phone_number: phoneNumber,
          message_text: '',
          latitude: lat,
          longitude: lng,
          location_name: locName,
        });
        setCurrentStep(res.current_step);
        setMessages((prev) => [
          ...prev,
          {
            id: `bl-${Date.now()}`,
            sender: 'bot',
            text: res.bot_reply,
            timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
            trackingId: res.tracking_id,
            interactiveOptions: res.interactive_options || undefined,
            allowLocationShare: res.allow_location_share || false,
          },
        ]);
      } finally {
        setIsSending(false);
      }
    };

    if (typeof navigator !== 'undefined' && 'geolocation' in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => sendCoords(pos.coords.latitude, pos.coords.longitude),
        () => sendCoords(13.23868, 74.7484, 'Kaup Gram Panchayat'),
        { timeout: 6000 }
      );
    } else {
      sendCoords(13.23868, 74.7484, 'Kaup Gram Panchayat');
    }
  };

  const handleStartVoiceNote = async () => {
    if (isRecordingVoice || isSending) return;
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      alert('Microphone is not supported in this browser.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      voiceChunksRef.current = [];
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : '';
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) voiceChunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        if (timerRef.current) clearInterval(timerRef.current);
        const dur = recordingSeconds;
        setIsRecordingVoice(false);
        setRecordingSeconds(0);

        const audioBlob = new Blob(voiceChunksRef.current, { type: mimeType || 'audio/webm' });
        const voiceUserMsg: ChatMessage = {
          id: `uv-${Date.now()}`,
          sender: 'citizen',
          text: `🎙️ Voice Note (${chatLang === 'kn' ? 'ಕನ್ನಡ / Auto' : 'EN / Auto'} • ${dur}s)`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          isVoice: true,
        };
        setMessages((prev) => [...prev, voiceUserMsg]);
        setIsSending(true);

        try {
          const res = await simulateWhatsAppVoice(audioBlob, phoneNumber, chatLang);
          setCurrentStep(res.current_step);
          if (res.language === 'kn' || res.language === 'en') {
            setChatLang(res.language);
          }

          setMessages((prev) => [
            ...prev,
            {
              id: `bv-${Date.now()}`,
              sender: 'bot',
              text: res.bot_reply,
              timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
              trackingId: res.tracking_id,
              interactiveOptions: res.interactive_options || undefined,
              allowLocationShare: res.allow_location_share || false,
            },
          ]);
        } catch (err: any) {
          setMessages((prev) => [
            ...prev,
            {
              id: `berr-${Date.now()}`,
              sender: 'bot',
              text: '⚠️ ' + (err.message || 'Could not process voice note.'),
              timestamp: 'Just now',
            },
          ]);
        } finally {
          setIsSending(false);
        }
      };

      recorder.start(250);
      setIsRecordingVoice(true);
      setRecordingSeconds(0);
      timerRef.current = setInterval(() => setRecordingSeconds((s) => s + 1), 1000);
    } catch (err: any) {
      alert('Microphone permission denied: ' + err.message);
    }
  };

  const handleStopVoiceNote = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
  };

  const handleResetSession = () => {
    handleSendMessage('RESET', chatLang === 'kn' ? 'ರೀಸೆಟ್' : 'RESET');
  };

  const handleSwitchBotLanguage = (nextLang: 'en' | 'kn') => {
    setChatLang(nextLang);
    handleSendMessage(
      nextLang === 'kn' ? 'CMD_LANG_KN' : 'CMD_LANG_EN',
      nextLang === 'kn' ? 'ಕನ್ನಡ' : 'English',
      nextLang
    );
  };

  return (
    <div className="py-12 bg-slate-100 min-h-screen">
      <div className="max-w-6xl mx-auto px-4 sm:px-8">
        {/* Header Breadcrumbs */}
        <div className="mb-6">
          <div className="flex items-center gap-2 text-xs text-slate-500 mb-2">
            <Link href="/" className="hover:text-gov-primary">{t('navHome')}</Link>
            <span>/</span>
            <span className="text-slate-800 font-semibold">{t('waBreadcrumb')}</span>
          </div>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight flex flex-wrap items-center gap-3">
                <span className="text-emerald-600">{t('waTitle')}</span>
                <span className="text-xs bg-emerald-100 text-emerald-800 font-bold px-2.5 py-1 rounded-full uppercase tracking-wider">
                  {t('waSimBadge')}
                </span>
              </h1>
              <p className="text-sm text-slate-600 mt-1">{t('waSub')}</p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleSwitchBotLanguage(chatLang === 'en' ? 'kn' : 'en')}
                className="inline-flex items-center gap-1.5 text-xs font-bold bg-emerald-50 hover:bg-emerald-100 text-emerald-800 px-3.5 py-2 rounded-xl border border-emerald-200 transition"
              >
                <Languages className="w-3.5 h-3.5" />
                <span>{chatLang === 'en' ? 'Switch Bot: ಕನ್ನಡ' : 'Switch Bot: English'}</span>
              </button>
              <button
                onClick={handleResetSession}
                className="inline-flex items-center gap-2 text-xs font-semibold bg-white hover:bg-slate-50 text-slate-700 px-4 py-2 rounded-xl border border-slate-300 shadow-sm transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>{t('waResetBtn')}</span>
              </button>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          {/* Left Column: WhatsApp Phone Device Frame */}
          <div className="lg:col-span-7 flex justify-center">
            <div className="w-full max-w-md bg-white rounded-3xl shadow-2xl border-4 border-slate-800 overflow-hidden flex flex-col h-[690px]">
              {/* WhatsApp Device Top Bar */}
              <div className="bg-emerald-800 text-white px-4 py-3 flex items-center justify-between shadow-md">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full bg-emerald-700 flex items-center justify-center font-bold text-white text-base">
                    🏛️
                  </div>
                  <div>
                    <h3 className="font-bold text-sm tracking-wide leading-none">{t('waBotTitle')}</h3>
                    <span className="text-[10px] text-emerald-200">{t('waBotOnline')}</span>
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="text-[10px] bg-white/15 px-2 py-0.5 rounded font-bold uppercase">
                    {chatLang === 'kn' ? 'ಕನ್ನಡ' : 'EN'}
                  </span>
                  <div className="text-[11px] bg-emerald-700/80 px-2 py-0.5 rounded text-emerald-100 font-mono">
                    {phoneNumber}
                  </div>
                </div>
              </div>

              {/* Chat Message Stream */}
              <div
                className="flex-1 p-4 overflow-y-auto space-y-3 bg-[#E5DDD5]"
                style={{
                  backgroundImage: 'radial-gradient(#cbd5e1 1px, transparent 1px)',
                  backgroundSize: '16px 16px',
                }}
              >
                {messages.map((m, idx) => {
                  const isLastBot = m.sender === 'bot' && idx === messages.length - 1;
                  return (
                    <div
                      key={m.id}
                      className={`flex flex-col ${m.sender === 'citizen' ? 'items-end' : 'items-start'}`}
                    >
                      <div
                        className={`max-w-[88%] rounded-2xl overflow-hidden text-xs shadow-sm ${
                          m.sender === 'citizen'
                            ? m.isVoice || m.isLocation
                              ? 'bg-emerald-700 text-white rounded-tr-none font-semibold'
                              : 'bg-[#DCF8C6] text-slate-800 rounded-tr-none'
                            : 'bg-white text-slate-900 rounded-tl-none border border-slate-100'
                        }`}
                      >
                        <div className="px-4 py-2.5 whitespace-pre-line leading-relaxed">
                          {m.text}
                          <span
                            className={`block text-[9px] text-right mt-1 font-sans ${
                              m.isVoice || m.isLocation ? 'text-emerald-100' : 'text-slate-400'
                            }`}
                          >
                            {m.timestamp}
                          </span>
                        </div>

                        {/* Interactive WhatsApp Reply Buttons / Tap List (just like mobile WhatsApp!) */}
                        {m.interactiveOptions && m.interactiveOptions.length > 0 && isLastBot && (
                          <div className="border-t border-slate-200 divide-y divide-slate-100 bg-slate-50/70">
                            {m.interactiveOptions.map((opt) => (
                              <button
                                key={opt.id}
                                type="button"
                                disabled={isSending}
                                onClick={() => handleSendMessage(opt.id, opt.title)}
                                className="w-full px-4 py-2.5 text-center font-bold text-emerald-700 hover:bg-emerald-50 transition flex items-center justify-center gap-2 text-xs disabled:opacity-50"
                              >
                                <CornerDownLeft className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                                <span>{opt.title}</span>
                              </button>
                            ))}
                          </div>
                        )}

                        {/* Built-in WhatsApp Share Location Action */}
                        {m.allowLocationShare && isLastBot && (
                          <div className="border-t border-slate-200 bg-blue-50/60">
                            <button
                              type="button"
                              disabled={isSending}
                              onClick={handleShareWhatsAppLocation}
                              className="w-full px-4 py-2.5 text-center font-bold text-gov-primary hover:bg-blue-100/70 transition flex items-center justify-center gap-1.5 text-xs disabled:opacity-50"
                            >
                              <MapPin className="w-3.5 h-3.5 text-red-500 shrink-0" />
                              <span>
                                {chatLang === 'kn'
                                  ? '📍 ಪ್ರಸ್ತುತ ಸ್ಥಳ ಹಂಚಿಕೊಳ್ಳಿ (Share Location)'
                                  : '📍 Share Current Location Pin'}
                              </span>
                            </button>
                          </div>
                        )}
                      </div>

                      {m.trackingId && (
                        <Link
                          href={`/track?id=${m.trackingId}`}
                          className="mt-1.5 inline-flex items-center gap-1 bg-gov-primary hover:bg-blue-900 text-white text-[11px] font-bold px-3 py-1 rounded-full shadow transition"
                        >
                          <span>{t('regTrackBtn')}</span>
                          <ExternalLink className="w-3 h-3" />
                        </Link>
                      )}
                    </div>
                  );
                })}
                <div ref={messagesEndRef} />
              </div>

              {/* Quick Sample Text Helpers */}
              <div className="bg-slate-100 border-t border-slate-200 px-3 py-2 flex items-center gap-2 overflow-x-auto text-[11px]">
                <span className="text-slate-500 font-medium shrink-0">{t('waQuickReply')}</span>
                <button
                  onClick={() => handleSendMessage('CMD_REGISTER', chatLang === 'kn' ? 'ದೂರು ದಾಖಲಿಸಿ' : 'Register a complaint')}
                  className="bg-white hover:bg-emerald-50 text-slate-700 px-2.5 py-1 rounded-full border border-slate-300 font-medium shrink-0 transition"
                >
                  {chatLang === 'kn' ? 'ದೂರು ದಾಖಲಿಸಿ' : 'Register a complaint'}
                </button>
                <button
                  onClick={handleShareWhatsAppLocation}
                  className="bg-white hover:bg-blue-50 text-gov-primary px-2.5 py-1 rounded-full border border-blue-200 font-medium shrink-0 transition"
                >
                  {chatLang === 'kn' ? '📍 ಸ್ಥಳ ಹಂಚಿ' : '📍 Share Pin'}
                </button>
                <button
                  onClick={() => handleSendMessage('TRACK GS-2026-1001')}
                  className="bg-white hover:bg-emerald-50 text-slate-700 px-2.5 py-1 rounded-full border border-slate-300 font-medium shrink-0 transition"
                >
                  TRACK GS-2026-1001
                </button>
                <button
                  onClick={() => handleSendMessage('CMD_HELP', chatLang === 'kn' ? 'ಸಹಾಯ (Help)' : 'Help')}
                  className="bg-white hover:bg-amber-50 text-amber-800 px-2.5 py-1 rounded-full border border-amber-200 font-medium shrink-0 transition"
                >
                  {chatLang === 'kn' ? '❓ ಸಹಾಯ' : '❓ Help'}
                </button>
                <button
                  onClick={handleResetSession}
                  className="bg-white hover:bg-red-50 text-red-700 px-2.5 py-1 rounded-full border border-red-200 font-medium shrink-0 transition"
                >
                  {chatLang === 'kn' ? '🔄 ರೀಸೆಟ್' : '🔄 Reset'}
                </button>
              </div>

              {/* Input Area with Location Pin, Voice Note Recorder & Send */}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSendMessage();
                }}
                className="bg-white p-3 border-t border-slate-200 flex items-center gap-2"
              >
                <button
                  type="button"
                  onClick={handleShareWhatsAppLocation}
                  disabled={isSending || isRecordingVoice}
                  title={chatLang === 'kn' ? 'ಸ್ಥಳ ಹಂಚಿಕೊಳ್ಳಿ (Share Location)' : 'Share Location Pin'}
                  className="w-9 h-9 rounded-full bg-slate-100 hover:bg-blue-50 text-gov-primary flex items-center justify-center transition shrink-0 border border-slate-200"
                >
                  <MapPin className="w-4 h-4 text-red-500" />
                </button>
                <input
                  type="text"
                  placeholder={t('waInputPlaceholder')}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  disabled={isRecordingVoice}
                  className="flex-1 px-4 py-2.5 rounded-full border border-slate-300 text-xs focus:ring-2 focus:ring-emerald-600 focus:border-emerald-600 outline-none"
                />
                {isRecordingVoice ? (
                  <button
                    type="button"
                    onClick={handleStopVoiceNote}
                    title={t('waStopVoice')}
                    className="px-3 h-10 rounded-full bg-red-600 hover:bg-red-700 text-white flex items-center gap-1.5 text-xs font-bold animate-pulse shrink-0 shadow"
                  >
                    <Square className="w-3.5 h-3.5 fill-white" />
                    <span>{recordingSeconds}s</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={handleStartVoiceNote}
                    disabled={isSending}
                    title={t('waHoldOrClickMic')}
                    className="w-10 h-10 rounded-full bg-amber-500 hover:bg-amber-600 text-white flex items-center justify-center transition disabled:opacity-50 shrink-0 shadow"
                  >
                    {isSending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Mic className="w-4 h-4" />}
                  </button>
                )}
                <button
                  type="submit"
                  disabled={isSending || !inputText.trim() || isRecordingVoice}
                  className="w-10 h-10 rounded-full bg-emerald-600 hover:bg-emerald-700 text-white flex items-center justify-center transition disabled:opacity-50 shrink-0 shadow"
                >
                  <Send className="w-4 h-4 ml-0.5" />
                </button>
              </form>
            </div>
          </div>

          {/* Right Column: Integration Details & Live Instructions */}
          <div className="lg:col-span-5 space-y-6">
            <div className="bg-white rounded-2xl p-6 border border-slate-200 shadow-sm space-y-4">
              <h3 className="font-bold text-base text-slate-900 flex items-center gap-2">
                <Info className="w-4 h-4 text-gov-primary" />
                <span>{t('waHowTitle')}</span>
              </h3>
              <p className="text-xs text-slate-600 leading-relaxed">
                {lang === 'KN'
                  ? 'ಗ್ರಾಮೀಣ ನಾಗರಿಕರು ಮತ್ತು ಹಿರಿಯರು ಸಂಖ್ಯೆಗಳನ್ನು ಟೈಪ್ ಮಾಡುವ ಬದಲು ನೇರವಾಗಿ ವಾಟ್ಸಾಪ್ ಬಟನ್‌ಗಳನ್ನು ಒತ್ತುವ ಮೂಲಕ ಅಥವಾ ಧ್ವನಿ ಸಂದೇಶ (Voice Note) ಕಳುಹಿಸಿ ದೂರು ದಾಖಲಿಸಬಹುದು.'
                  : 'Designed specifically for rural & elderly citizens: tap interactive WhatsApp reply buttons and category lists instead of memorizing codes, speak in Kannada or English via Voice Notes, and share your exact spot using WhatsApp Location.'}
              </p>

              <div className="space-y-3 pt-2 text-xs">
                <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
                  <span className="font-bold text-emerald-900 block mb-1">
                    {lang === 'KN'
                      ? '1. ಟ್ಯಾಪ್-ಆಧಾರಿತ ಸುಲಭ ಬಟನ್‌ಗಳು (Tap Buttons)'
                      : '1. Tap-to-Select Interactive Buttons & Category List'}
                  </span>
                  <p className="text-emerald-800">
                    {lang === 'KN'
                      ? 'ದೂರು ದಾಖಲಿಸಿ, ಸ್ಥಿತಿ ಪರಿಶೀಲಿಸಿ, ವಿಭಾಗ ಆಯ್ಕೆ, ಸ್ಕಿಪ್ ಮತ್ತು ದೃಢೀಕರಣ — ಎಲ್ಲವೂ ಒಂದೇ ಟ್ಯಾಪ್‌ನಲ್ಲಿ ಲಭ್ಯ.'
                      : 'Predefined WhatsApp Reply Buttons and Interactive Category Menus let citizens tap directly — no need to memorize command numbers.'}
                  </p>
                </div>

                <div className="p-3 rounded-xl bg-blue-50 border border-blue-200">
                  <span className="font-bold text-blue-900 block mb-1">
                    {lang === 'KN'
                      ? '2. ಧ್ವನಿ ವಿವರಣೆ + ವಾಟ್ಸಾಪ್ ಸ್ಥಳ ಹಂಚಿಕೆ (GPS & ವಿಳಾಸ)'
                      : '2. Voice Description + Built-in Share Location & Address/Pincode'}
                  </span>
                  <p className="text-blue-800">
                    {lang === 'KN'
                      ? 'ಕನ್ನಡ ಧ್ವನಿ ಸಂದೇಶವು ದೂರಿನ ವಿವರಣೆಯಾಗಿ ದಾಖಲಾಗುತ್ತದೆ (ಮೂಲ ಧ್ವನಿ ಪಠ್ಯದೊಂದಿಗೆ). ನಂತರ ವಾಟ್ಸಾಪ್ ಸ್ಥಳ ಹಂಚಿಕೆ (ಐಚ್ಛಿಕ), ಗ್ರಾಮ, ವಾರ್ಡ್, ವಿಳಾಸ ಮತ್ತು ಪಿನ್‌ಕೋಡ್ ಪಡೆಯಲಾಗುತ್ತದೆ.'
                      : 'Kannada or English voice notes accurately fill the Complaint Description (preserving original speech), then guide citizens through optional WhatsApp Share Location Pin, Village, Ward, Address & Pincode.'}
                  </p>
                </div>

                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="font-bold text-slate-800 block mb-1">
                    {lang === 'KN'
                      ? '3. ಸ್ವಯಂಚಾಲಿತ ದ್ವಿಭಾಷಾ ಅಧಿಸೂಚನೆಗಳು'
                      : '3. Automated Bilingual Status Updates'}
                  </span>
                  <p className="text-slate-600">
                    {lang === 'KN'
                      ? 'ಅಧಿಕಾರಿಗಳು ದೂರಿನ ಸ್ಥಿತಿಯನ್ನು ನವೀಕರಿಸಿದಾಗ, ನಾಗರಿಕರಿಗೆ ಅವರ ಆಯ್ಕೆಯ ಭಾಷೆಯಲ್ಲಿ ತಕ್ಷಣ ವಾಟ್ಸಾಪ್ ಸಂದೇಶ ಬರುತ್ತದೆ.'
                      : 'When Panchayat officers update status in the CRM, outbound WhatsApp updates are sent in the citizen’s preferred language.'}
                  </p>
                </div>
              </div>

              <div className="pt-2 border-t border-slate-100 text-[11px] text-slate-500 flex items-center justify-between">
                <span>Current Session Step: <b className="font-mono text-slate-800">{currentStep}</b></span>
                <span>Language: <b className="uppercase text-emerald-700">{chatLang}</b></span>
              </div>
            </div>

            <div className="bg-slate-900 text-white rounded-2xl p-6 shadow-sm space-y-4">
              <div className="flex items-center gap-2 text-amber-400 font-bold text-sm">
                <Smartphone className="w-4 h-4" />
                <span>Meta WhatsApp Cloud API Production Setup</span>
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                Supports interactive buttons, interactive list menus, <code className="text-amber-300">location</code> pins, images, and <code className="text-amber-300">audio/voice</code> webhooks.
              </p>
              <div className="bg-slate-800 p-3.5 rounded-xl font-mono text-[11px] text-emerald-400 space-y-1">
                <p># Callback URL in Meta Developer Dashboard:</p>
                <p className="text-white">https://your-ngrok-url.ngrok-free.app/api/whatsapp/webhook</p>
                <p className="pt-2"># Webhook Verify Token:</p>
                <p className="text-white">gramseva_webhook_secret_token_2026</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
