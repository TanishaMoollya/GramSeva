'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { PlusCircle, ShieldCheck } from 'lucide-react';
import MyComplaintsList from '@/components/MyComplaintsList';
import { fetchCitizenProfile } from '@/lib/api';
import { CitizenProfile } from '@/types';
import { useLanguage } from '@/i18n/LanguageContext';

export default function MyComplaintsPage() {
  const router = useRouter();
  const { t } = useLanguage();
  const [citizen, setCitizen] = useState<CitizenProfile | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    fetchCitizenProfile().then((profile) => {
      if (!mounted) return;
      if (!profile) {
        router.replace('/login?next=/my-complaints');
        return;
      }
      setCitizen(profile);
      setLoading(false);
    });
    return () => {
      mounted = false;
    };
  }, [router]);

  if (loading || !citizen) {
    return (
      <div className="py-24 text-center">
        <div className="w-8 h-8 border-4 border-gov-primary border-t-transparent rounded-full animate-spin mx-auto mb-2" />
        <p className="text-xs text-slate-500 font-semibold">Loading your complaints...</p>
      </div>
    );
  }

  return (
    <div className="py-10 bg-slate-50 min-h-screen">
      <div className="max-w-5xl mx-auto px-4 sm:px-8 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-xs text-slate-500 mb-1.5">
              <Link href="/" className="hover:text-gov-primary">
                {t('navHome')}
              </Link>
              <span>/</span>
              <span className="text-slate-800 font-semibold">{t('myCompBreadcrumb')}</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
              {t('myCompTitle')}
            </h1>
            <div className="flex flex-wrap items-center gap-2 mt-1.5 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-bold">
                <ShieldCheck className="w-3.5 h-3.5" />
                {citizen.full_name}
              </span>
              <span className="text-slate-500">{citizen.email}</span>
              <span className="text-slate-500">&bull; {citizen.phone}</span>
            </div>
          </div>

          <Link
            href="/register"
            className="inline-flex items-center justify-center gap-2 bg-gov-primary hover:bg-blue-900 text-white font-bold px-5 py-2.5 rounded-xl shadow transition text-sm shrink-0"
          >
            <PlusCircle className="w-4 h-4" />
            <span>{t('myCompFileNewBtn')}</span>
          </Link>
        </div>

        <MyComplaintsList compact={false} />
      </div>
    </div>
  );
}
