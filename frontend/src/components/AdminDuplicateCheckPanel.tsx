'use client';

import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  MapPin,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { Complaint, DuplicateCheckResponse } from '@/types';
import { checkComplaintDuplicates } from '@/lib/api';
import { useLanguage } from '@/i18n/LanguageContext';

interface AdminDuplicateCheckPanelProps {
  complaint: Complaint;
  onMarkAsDuplicate: (matchedTrackingId: string) => void;
  onConfirmNewIssue?: (matchedTrackingId: string) => void;
}

export default function AdminDuplicateCheckPanel({
  complaint,
  onMarkAsDuplicate,
  onConfirmNewIssue,
}: AdminDuplicateCheckPanelProps) {
  const { t, translateCategory, translateStatus } = useLanguage();

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<DuplicateCheckResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [confirmedAsNew, setConfirmedAsNew] = useState(false);

  const runCheck = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    setConfirmedAsNew(false);
    try {
      const res = await checkComplaintDuplicates(complaint.id);
      setResult(res);
    } catch (err: any) {
      setErrorMsg(err.message || 'Could not run duplicate verification.');
    } finally {
      setLoading(false);
    }
  }, [complaint.id]);

  useEffect(() => {
    runCheck();
  }, [runCheck]);

  const formatDate = (isoString: string) => {
    if (!isoString) return '—';
    const d = new Date(isoString);
    if (Number.isNaN(d.getTime())) return isoString;
    return d.toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' });
  };

  return (
    <div className="p-4 rounded-2xl border border-slate-200 bg-white space-y-3 text-xs shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-gov-primary" />
          <span className="font-bold text-slate-800 uppercase tracking-wider text-[11px]">
            {t('adminDupHeading')}
          </span>
        </div>
        <button
          type="button"
          onClick={runCheck}
          disabled={loading}
          className="inline-flex items-center gap-1 text-[11px] font-bold text-gov-primary hover:bg-blue-50 border border-blue-200 px-2.5 py-1 rounded-lg transition disabled:opacity-60"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
          <span>{t('adminDupRecheckBtn')}</span>
        </button>
      </div>

      {loading && (
        <div className="flex items-center gap-2 p-3 rounded-xl bg-slate-50 border border-slate-200 text-slate-600">
          <div className="w-3.5 h-3.5 border-2 border-gov-primary border-t-transparent rounded-full animate-spin shrink-0" />
          <span>{t('adminDupChecking')}</span>
        </div>
      )}

      {!loading && errorMsg && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs">
          {errorMsg}
        </div>
      )}

      {!loading && !errorMsg && result && (!result.duplicate_found || confirmedAsNew) && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 flex items-start gap-3">
          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-bold text-emerald-900">
              {confirmedAsNew ? t('adminDupConfirmedNewBadge') : t('adminDupNewIssueTitle')}
            </p>
            <p className="text-[11px] text-emerald-800 mt-0.5">
              {t('adminDupNewIssueSub')}
            </p>
          </div>
        </div>
      )}

      {!loading && !errorMsg && result && result.duplicate_found && !confirmedAsNew && (
        <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-300 space-y-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
            <div>
              <p className="font-extrabold text-amber-900 text-xs sm:text-sm">
                {t('adminDupFoundTitle')} ({result.matching_complaints.length})
              </p>
              <p className="text-[11px] text-amber-800 mt-0.5">
                {t('adminDupFoundSub')}
              </p>
            </div>
          </div>

          <div className="space-y-2">
            {result.matching_complaints.map((match) => {
              const simPct = Math.round(match.similarity_score * 100);
              const distText =
                match.distance_in_metres !== null && match.distance_in_metres !== undefined
                  ? `${Math.round(match.distance_in_metres)}m ${t('dupDistanceAway')}`
                  : t('dupDistanceSameArea');

              return (
                <div
                  key={match.complaint_id || match.tracking_id}
                  className="bg-white rounded-xl border border-amber-200 p-3 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono font-extrabold text-gov-primary text-xs">
                        {match.tracking_id}
                      </span>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                        {translateStatus(match.status)}
                      </span>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900">
                        {simPct}% {t('dupSimilarity')}
                      </span>
                      <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-blue-50 text-blue-800">
                        {distText}
                      </span>
                    </div>
                    <span className="text-[10px] text-slate-400">{formatDate(match.created_at)}</span>
                  </div>

                  <div className="text-[11px] text-slate-600 flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span>
                      <b>{translateCategory(match.category)}</b>
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="w-3 h-3 text-emerald-600" />
                      {match.reported_location}
                    </span>
                  </div>

                  <p className="text-[11px] text-slate-800 leading-relaxed bg-slate-50 p-2 rounded-lg border border-slate-100">
                    {match.description}
                  </p>

                  <div className="flex justify-end">
                    <Link
                      href={`/track?id=${encodeURIComponent(match.tracking_id)}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[11px] font-bold text-gov-primary hover:underline inline-flex items-center gap-1"
                    >
                      <span>{t('adminDupViewMatchBtn')} ({match.tracking_id})</span>
                      <ExternalLink className="w-3 h-3" />
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <button
              type="button"
              onClick={() => onMarkAsDuplicate(result.matching_complaints[0].tracking_id)}
              className="flex-1 min-w-[200px] bg-red-600 hover:bg-red-700 text-white font-bold px-3 py-2 rounded-xl text-[11px] transition inline-flex items-center justify-center gap-1.5 shadow-sm"
            >
              <XCircle className="w-3.5 h-3.5" />
              <span>{t('adminDupMarkRejectBtn')}</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setConfirmedAsNew(true);
                if (onConfirmNewIssue) {
                  onConfirmNewIssue(result.matching_complaints[0].tracking_id);
                }
              }}
              className="flex-1 min-w-[160px] bg-white hover:bg-emerald-50 text-emerald-800 border border-emerald-300 font-bold px-3 py-2 rounded-xl text-[11px] transition inline-flex items-center justify-center gap-1.5"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>{t('adminDupConfirmNewBtn')}</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
