'use client';

import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import {
  ArrowRight,
  Building,
  Calendar,
  FileText,
  RefreshCw,
  Tag,
} from 'lucide-react';
import { Complaint } from '@/types';
import { fetchMyComplaints } from '@/lib/api';
import { useLanguage } from '@/i18n/LanguageContext';

interface MyComplaintsListProps {
  compact?: boolean;
  refreshTrigger?: number;
}

const STATUS_BADGE: Record<string, string> = {
  Submitted: 'bg-blue-50 text-blue-700 border-blue-200',
  'Under Review': 'bg-indigo-50 text-indigo-700 border-indigo-200',
  Assigned: 'bg-amber-50 text-amber-800 border-amber-200',
  'In Progress': 'bg-orange-50 text-orange-800 border-orange-200',
  Resolved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Rejected: 'bg-red-50 text-red-700 border-red-200',
};

export default function MyComplaintsList({ compact = false, refreshTrigger = 0 }: MyComplaintsListProps) {
  const { t, translateStatus, translateCategory, translateDepartment } = useLanguage();
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadComplaints = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await fetchMyComplaints();
      setComplaints(data);
    } catch (err: any) {
      setErrorMsg(err.message || 'Could not load your complaints.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadComplaints();
  }, [loadComplaints, refreshTrigger]);

  const formatDate = (iso: string) => {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' });
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="px-5 py-4 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm sm:text-base font-extrabold text-slate-900 flex items-center gap-2">
            <FileText className="w-4 h-4 text-gov-primary" />
            <span>{t('myCompTitle')}</span>
            {!loading && (
              <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-gov-primary/10 text-gov-primary">
                {complaints.length}
              </span>
            )}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">{t('myCompSub')}</p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadComplaints}
            disabled={loading}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-gov-primary bg-white border border-slate-200 px-3 py-1.5 rounded-lg transition disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t('myCompRefreshBtn')}</span>
          </button>
          {compact && complaints.length > 3 && (
            <Link
              href="/my-complaints"
              className="text-xs font-bold text-gov-primary hover:underline px-2 py-1"
            >
              View All ({complaints.length})
            </Link>
          )}
        </div>
      </div>

      <div className="p-5">
        {loading ? (
          <div className="py-6 flex items-center justify-center gap-2 text-xs text-slate-500">
            <div className="w-4 h-4 border-2 border-gov-primary border-t-transparent rounded-full animate-spin" />
            <span>Loading complaints...</span>
          </div>
        ) : errorMsg ? (
          <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {errorMsg}
          </div>
        ) : complaints.length === 0 ? (
          <div className="py-6 text-center space-y-1.5">
            <p className="text-sm font-bold text-slate-700">{t('myCompEmptyTitle')}</p>
            <p className="text-xs text-slate-500">{t('myCompEmptySub')}</p>
          </div>
        ) : (
          <div className="space-y-3">
            {(compact ? complaints.slice(0, 3) : complaints).map((c) => {
              const badgeCls =
                STATUS_BADGE[c.status] || 'bg-slate-100 text-slate-700 border-slate-200';
              return (
                <div
                  key={c.id}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:border-blue-300 transition"
                >
                  <div className="space-y-1.5 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-extrabold text-sm text-gov-primary bg-white border border-slate-200 px-2.5 py-0.5 rounded-lg">
                        {c.tracking_id}
                      </span>
                      <span className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${badgeCls}`}>
                        {translateStatus(c.status)}
                      </span>
                      <span className="text-[11px] text-slate-500 inline-flex items-center gap-1">
                        <Calendar className="w-3 h-3" />
                        {formatDate(c.created_at)}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
                      <span className="inline-flex items-center gap-1 font-semibold text-slate-800">
                        <Tag className="w-3.5 h-3.5 text-gov-primary" />
                        {translateCategory(c.category)}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Building className="w-3.5 h-3.5 text-emerald-600" />
                        <span className="text-slate-500">{t('myCompDeptLabel')}</span>
                        <span className="font-semibold text-slate-800">
                          {c.assigned_department_name
                            ? translateDepartment(c.assigned_department_name)
                            : t('myCompUnassigned')}
                        </span>
                      </span>
                    </div>

                    <p className="text-xs text-slate-700 line-clamp-2">{c.description}</p>
                  </div>

                  <div className="shrink-0">
                    <Link
                      href={`/track?id=${encodeURIComponent(c.tracking_id)}`}
                      className="inline-flex items-center gap-1.5 bg-gov-primary hover:bg-blue-900 text-white font-bold text-xs px-4 py-2 rounded-xl shadow-sm transition"
                    >
                      <span>{t('myCompViewTrack')}</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
