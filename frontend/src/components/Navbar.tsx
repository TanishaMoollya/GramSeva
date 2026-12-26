'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { 
  Building2, 
  FileText, 
  Search, 
  MessageSquare, 
  ShieldCheck, 
  Menu,
  X,
  Languages,
  UserCheck,
  LogIn,
  LogOut,
  ClipboardList
} from 'lucide-react';
import { useLanguage } from '@/i18n/LanguageContext';
import {
  CITIZEN_AUTH_EVENT,
  fetchCitizenProfile,
  getStoredCitizenUser,
  logoutCitizen,
} from '@/lib/api';
import { CitizenProfile } from '@/types';

export default function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [citizenUser, setCitizenUser] = useState<CitizenProfile | null>(null);
  const { lang, toggleLanguage, t } = useLanguage();

  useEffect(() => {
    const syncCitizen = () => {
      setCitizenUser(getStoredCitizenUser());
    };
    syncCitizen();
    fetchCitizenProfile().then((p) => setCitizenUser(p)).catch(() => {});

    window.addEventListener(CITIZEN_AUTH_EVENT, syncCitizen);
    window.addEventListener('storage', syncCitizen);
    return () => {
      window.removeEventListener(CITIZEN_AUTH_EVENT, syncCitizen);
      window.removeEventListener('storage', syncCitizen);
    };
  }, [pathname]);

  const handleCitizenLogout = async () => {
    await logoutCitizen();
    setCitizenUser(null);
    setMobileMenuOpen(false);
    if (pathname === '/my-complaints') {
      router.push('/');
    }
  };

  const navLinks = [
    { href: '/', label: t('navHome'), icon: Building2 },
    { href: '/register', label: t('navRegister'), icon: FileText },
    { href: '/track', label: t('navTrack'), icon: Search },
    ...(citizenUser ? [{ href: '/my-complaints', label: t('navMyComplaints'), icon: ClipboardList }] : []),
    { href: '/whatsapp', label: t('navWhatsapp'), icon: MessageSquare },
    { href: '/admin', label: t('navAdmin'), icon: ShieldCheck },
  ];

  return (
    <header className="bg-white border-b border-slate-200 sticky top-0 z-50 shadow-sm">
      {/* Top Government Banner */}
      <div className="bg-gov-primary text-white text-xs py-1.5 px-4 sm:px-8">
        <div className="max-w-7xl mx-auto flex justify-between items-center">
          <div className="flex items-center gap-2">
            <span className="font-semibold tracking-wide">
              🇮🇳 {t('govBanner')}
            </span>
          </div>
          <div className="flex items-center gap-4 text-[11px]">
           
            <button
              onClick={toggleLanguage}
              className="flex items-center gap-1 bg-white/20 hover:bg-white/30 px-2 py-0.5 rounded transition font-medium"
              title="Toggle English / Kannada"
            >
              <Languages className="w-3 h-3" />
              <span>{lang === 'EN' ? 'ಕನ್ನಡ' : 'English'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Main Navbar */}
      <div className="max-w-7xl mx-auto px-4 sm:px-8 h-16 flex items-center justify-between">
        {/* Brand Logo */}
        <Link href="/" className="flex items-center gap-3 group">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-gov-primary to-blue-700 flex items-center justify-center text-white shadow-md group-hover:scale-105 transition-transform">
            <Building2 className="w-6 h-6 text-amber-300" />
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <span className="font-extrabold text-xl tracking-tight text-slate-900">Gram<span className="text-gov-secondary">Seva</span></span>
              <span className="text-[10px] bg-emerald-100 text-emerald-800 font-bold px-1.5 py-0.2 rounded-full uppercase tracking-wider"></span>
            </div>
            <p className="text-[10px] text-slate-500 font-medium -mt-0.5">
              {t('brandTagline')}
            </p>
          </div>
        </Link>

        {/* Desktop Links */}
        <nav className="hidden md:flex items-center gap-1">
          {navLinks.map((link) => {
            const Icon = link.icon;
            const isActive = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-semibold transition-colors ${
                  isActive
                    ? 'bg-gov-primary/10 text-gov-primary'
                    : 'text-slate-600 hover:text-gov-primary hover:bg-slate-50'
                }`}
              >
                <Icon className="w-4 h-4" />
                {link.label}
              </Link>
            );
          })}

          {citizenUser ? (
            <div className="ml-2 pl-2 border-l border-slate-200 flex items-center gap-2">
              <span
                title={citizenUser.email}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-bold max-w-[140px] truncate"
              >
                <UserCheck className="w-3.5 h-3.5 shrink-0 text-emerald-600" />
                <span className="truncate">{citizenUser.full_name.split(' ')[0]}</span>
              </span>
              <button
                type="button"
                onClick={handleCitizenLogout}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-bold text-slate-600 hover:text-red-700 hover:bg-red-50 transition"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>{t('navLogout')}</span>
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className={`ml-2 flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-bold border transition ${
                pathname === '/login'
                  ? 'bg-gov-primary text-white border-gov-primary'
                  : 'bg-blue-50 text-gov-primary border-blue-200 hover:bg-blue-100'
              }`}
            >
              <LogIn className="w-3.5 h-3.5" />
              <span>{t('navCitizenLogin')}</span>
            </Link>
          )}
        </nav>

        {/* Mobile menu button */}
        <div className="flex items-center gap-2 md:hidden">
          <button
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="p-2 text-slate-700 hover:bg-slate-100 rounded-lg"
          >
            {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </div>
      </div>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="md:hidden border-t border-slate-200 bg-white px-4 py-3 space-y-1 shadow-lg">
          {navLinks.map((link) => {
            const Icon = link.icon;
            const isActive = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                onClick={() => setMobileMenuOpen(false)}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-semibold ${
                  isActive
                    ? 'bg-gov-primary/10 text-gov-primary'
                    : 'text-slate-700 hover:bg-slate-50'
                }`}
              >
                <Icon className="w-5 h-5 text-gov-primary" />
                {link.label}
              </Link>
            );
          })}

          <div className="pt-2 border-t border-slate-100">
            {citizenUser ? (
              <div className="flex items-center justify-between px-3 py-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-700">
                  <UserCheck className="w-4 h-4" />
                  {citizenUser.full_name}
                </span>
                <button
                  type="button"
                  onClick={handleCitizenLogout}
                  className="inline-flex items-center gap-1 text-xs font-bold text-red-600 px-2.5 py-1 rounded-lg hover:bg-red-50"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span>{t('navLogout')}</span>
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                onClick={() => setMobileMenuOpen(false)}
                className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-bold text-gov-primary bg-blue-50"
              >
                <LogIn className="w-5 h-5" />
                <span>{t('navCitizenLogin')}</span>
              </Link>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
