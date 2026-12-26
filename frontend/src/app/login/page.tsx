'use client';

import React, { useState, useEffect, Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  KeyRound,
  Mail,
  Phone,
  RefreshCw,
  ShieldCheck,
  User,
} from 'lucide-react';
import {
  fetchCitizenProfile,
  requestCitizenOtp,
  verifyCitizenOtp,
} from '@/lib/api';
import { useLanguage } from '@/i18n/LanguageContext';

function CitizenLoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNext = searchParams.get('next') || '/register';
  const nextUrl = rawNext.startsWith('/') && !rawNext.startsWith('//') ? rawNext : '/register';

  const { t } = useLanguage();

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [step, setStep] = useState<'details' | 'otp'>('details');

  const [fullName, setFullName] = useState('');
  const [phoneDigits, setPhoneDigits] = useState('');
  const [email, setEmail] = useState('');
  const [otp, setOtp] = useState('');

  const [cooldown, setCooldown] = useState(0);
  const [demoOtpHint, setDemoOtpHint] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [checkingExisting, setCheckingExisting] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    fetchCitizenProfile()
      .then((profile) => {
        if (mounted && profile) {
          router.replace(nextUrl);
        }
      })
      .finally(() => {
        if (mounted) setCheckingExisting(false);
      });
    return () => {
      mounted = false;
    };
  }, [router, nextUrl]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setInterval(() => {
      setCooldown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldown]);

  const INVALID_NAME_CHAR_REGEX = new RegExp("[^\\p{L}\\p{M}\\s.'-]", 'gu');
  const LETTER_REGEX = new RegExp('\\p{L}', 'gu');

  const handleNameInput = (raw: string) => {
    const sanitized = raw.replace(INVALID_NAME_CHAR_REGEX, '');
    setFullName(sanitized);
    if (raw !== sanitized) {
      setErrorMsg(t('errNameNoNumbers'));
    } else if (errorMsg === t('errNameNoNumbers')) {
      setErrorMsg(null);
    }
  };

  const handlePhoneInput = (raw: string) => {
    const digits = raw.replace(/\D/g, '').slice(0, 10);
    setPhoneDigits(digits);
    if (raw.replace(/\D/g, '') !== raw) {
      setErrorMsg(t('errPhoneDigitsOnly'));
    } else if (errorMsg === t('errPhoneDigitsOnly')) {
      setErrorMsg(null);
    }
  };

  const handleSendOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setErrorMsg(null);
    setInfoMsg(null);

    const cleanEmail = email.trim().toLowerCase();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(cleanEmail)) {
      setErrorMsg('Please enter a valid Gmail / email address.');
      return;
    }

    if (mode === 'register') {
      const trimmedName = fullName.trim();
      const letters = trimmedName.match(LETTER_REGEX) || [];
      if (letters.length < 2) {
        setErrorMsg(t('errNameMinLen'));
        return;
      }
      if (!/^\d{10}$/.test(phoneDigits)) {
        setErrorMsg(t('errPhoneExact10'));
        return;
      }
    }

    setLoading(true);
    try {
      const res = await requestCitizenOtp({
        mode,
        email: cleanEmail,
        full_name: mode === 'register' ? fullName.trim() : undefined,
        phone: mode === 'register' ? `+91${phoneDigits}` : undefined,
      });
      setStep('otp');
      setCooldown(res.cooldown_seconds || 60);
      setDemoOtpHint(res.demo_otp || null);
      setInfoMsg(res.message);
      setOtp('');
    } catch (err: any) {
      setErrorMsg(err.message || 'Could not send OTP.');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    const cleanOtp = otp.replace(/\D/g, '').slice(0, 6);
    if (cleanOtp.length !== 6) {
      setErrorMsg('Please enter the 6-digit verification OTP.');
      return;
    }

    setLoading(true);
    try {
      await verifyCitizenOtp({
        email: email.trim().toLowerCase(),
        otp: cleanOtp,
      });
      router.push(nextUrl);
    } catch (err: any) {
      setErrorMsg(err.message || 'OTP verification failed.');
    } finally {
      setLoading(false);
    }
  };

  if (checkingExisting) {
    return (
      <div className="py-24 text-center">
        <div className="w-8 h-8 border-4 border-gov-primary border-t-transparent rounded-full animate-spin mx-auto mb-2" />
        <p className="text-xs text-slate-500 font-semibold">Checking citizen session...</p>
      </div>
    );
  }

  return (
    <div className="min-h-[82vh] bg-slate-50 py-12 px-4 sm:px-8 flex items-center justify-center">
      <div className="w-full max-w-md bg-white rounded-3xl border border-slate-200 shadow-xl overflow-hidden">
        {/* Header */}
        <div className="bg-gradient-to-br from-slate-900 via-gov-primary to-blue-900 text-white p-7 text-center">
          <div className="inline-flex items-center gap-1.5 bg-white/15 border border-white/25 px-3 py-1 rounded-full text-[11px] font-bold uppercase tracking-wider mb-3">
            <ShieldCheck className="w-3.5 h-3.5 text-amber-300" />
            <span>{t('citAuthBadge')}</span>
          </div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t('citLoginTitle')}</h1>
          <p className="text-xs text-blue-100 mt-1.5 leading-relaxed">{t('citLoginSub')}</p>
        </div>

        <div className="p-6 sm:p-7 space-y-5">
          {/* Tabs: Login vs Register */}
          {step === 'details' && (
            <div className="grid grid-cols-2 bg-slate-100 p-1 rounded-xl border border-slate-200">
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setErrorMsg(null);
                  setInfoMsg(null);
                }}
                className={`py-2 text-xs font-bold rounded-lg transition ${
                  mode === 'login'
                    ? 'bg-white text-gov-primary shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t('citTabLogin')}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setErrorMsg(null);
                  setInfoMsg(null);
                }}
                className={`py-2 text-xs font-bold rounded-lg transition ${
                  mode === 'register'
                    ? 'bg-white text-gov-primary shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {t('citTabRegister')}
              </button>
            </div>
          )}

          {errorMsg && (
            <div role="alert" className="p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{errorMsg}</span>
            </div>
          )}

          {infoMsg && (
            <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-start gap-2.5">
              <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-600" />
              <span>{infoMsg}</span>
            </div>
          )}

          {demoOtpHint && step === 'otp' && (
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 text-xs flex items-center justify-between">
              <span className="font-semibold">{t('citDemoOtpLabel')}</span>
              <span className="font-mono font-extrabold text-sm tracking-widest bg-white px-2.5 py-0.5 rounded border border-amber-200">
                {demoOtpHint}
              </span>
            </div>
          )}

          {step === 'details' ? (
            <form onSubmit={handleSendOtp} className="space-y-4">
              {mode === 'register' && (
                <>
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">
                      {t('regFullName')} <span className="text-red-500">*</span>
                    </label>
                    <div className="relative">
                      <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
                      <input
                        type="text"
                        required
                        maxLength={100}
                        placeholder={t('regFullNamePlaceholder')}
                        value={fullName}
                        onChange={(e) => handleNameInput(e.target.value)}
                        className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-gov-primary focus:border-gov-primary"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">
                      {t('regPhone')} <span className="text-red-500">*</span>
                    </label>
                    <div className="flex items-center rounded-xl border border-slate-300 overflow-hidden focus-within:ring-2 focus-within:ring-gov-primary focus-within:border-gov-primary">
                      <span className="px-3 py-2.5 bg-slate-100 text-slate-700 text-sm font-bold border-r border-slate-200 inline-flex items-center gap-1">
                        <Phone className="w-3.5 h-3.5 text-slate-500" />
                        +91
                      </span>
                      <input
                        type="tel"
                        inputMode="numeric"
                        maxLength={10}
                        required
                        placeholder={t('regPhonePlaceholder')}
                        value={phoneDigits}
                        onChange={(e) => handlePhoneInput(e.target.value)}
                        className="w-full px-3 py-2.5 text-sm outline-none"
                      />
                      <span className="pr-3 text-[11px] font-semibold text-slate-400">
                        {phoneDigits.length}/10
                      </span>
                    </div>
                  </div>
                </>
              )}

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">
                  {t('citEmailLabel')} <span className="text-red-500">*</span>
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
                  <input
                    type="email"
                    required
                    placeholder={t('citEmailPlaceholder')}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-gov-primary focus:border-gov-primary"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full bg-gov-primary hover:bg-blue-900 text-white font-bold py-3 rounded-xl shadow-md transition flex items-center justify-center gap-2 text-sm disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>{t('citSendingOtp')}</span>
                  </>
                ) : (
                  <>
                    <span>{t('citSendOtpBtn')}</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyOtp} className="space-y-4">
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 text-xs space-y-1">
                <p className="font-bold text-slate-900">{t('citOtpStepTitle')}</p>
                <p className="text-slate-600">
                  {t('citOtpSentTo')} <strong className="text-slate-900">{email.trim().toLowerCase()}</strong>
                </p>
                <p className="text-[11px] text-slate-500">{t('citOtpExpiresHint')}</p>
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">
                  {t('citOtpInputLabel')} <span className="text-red-500">*</span>
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    required
                    autoFocus
                    placeholder="123456"
                    value={otp}
                    onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-300 text-lg font-mono font-extrabold tracking-[0.35em] text-center outline-none focus:ring-2 focus:ring-gov-primary focus:border-gov-primary"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading || otp.length !== 6}
                className="w-full bg-gov-primary hover:bg-blue-900 text-white font-bold py-3 rounded-xl shadow-md transition flex items-center justify-center gap-2 text-sm disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>{t('citVerifyingOtp')}</span>
                  </>
                ) : (
                  <>
                    <span>{t('citVerifyOtpBtn')}</span>
                    <CheckCircle2 className="w-4 h-4" />
                  </>
                )}
              </button>

              <div className="flex items-center justify-between pt-2 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setStep('details');
                    setOtp('');
                    setErrorMsg(null);
                  }}
                  className="text-slate-600 hover:text-slate-900 font-semibold inline-flex items-center gap-1"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  <span>{t('citChangeEmailBtn')}</span>
                </button>

                <button
                  type="button"
                  disabled={cooldown > 0 || loading}
                  onClick={() => handleSendOtp()}
                  className="text-gov-primary hover:underline font-bold inline-flex items-center gap-1 disabled:text-slate-400 disabled:no-underline"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>
                    {cooldown > 0
                      ? `${t('citResendIn')} ${cooldown}s`
                      : t('citResendOtpBtn')}
                  </span>
                </button>
              </div>
            </form>
          )}

          <div className="pt-3 border-t border-slate-100 text-center">
            <Link href="/" className="text-xs font-semibold text-slate-500 hover:text-gov-primary">
              &larr; {t('navHome')}
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function CitizenLoginPage() {
  return (
    <Suspense
      fallback={
        <div className="py-24 text-center">
          <div className="w-8 h-8 border-4 border-gov-primary border-t-transparent rounded-full animate-spin mx-auto mb-2" />
          <p className="text-xs text-slate-500 font-semibold">Loading Citizen Login...</p>
        </div>
      }
    >
      <CitizenLoginContent />
    </Suspense>
  );
}
