'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Calendar,
  CheckCircle2,
  ExternalLink,
  Eye,
  FileText,
  MapPin,
  PlusCircle,
  ShieldCheck,
  Tag,
  X,
} from 'lucide-react';
import { Complaint, DuplicateComplaintMatch } from '@/types';
import { trackComplaint } from '@/lib/api';
import { useLanguage } from '@/i18n/LanguageContext';

interface DuplicateWarningModalProps {
  matches: DuplicateComplaintMatch[];
  isSubmitting: boolean;
  onConfirmDifferentIssue: () => void;
  onDismissToEdit: () => void;
}

const STATUS_BADGE_COLORS: Record<string, string> = {
  Submitted: 'bg-blue-50 text-blue-700 border-blue-200',
  'Under Review': 'bg-indigo-50 text-indigo-700 border-indigo-200',
  Assigned: 'bg-amber-50 text-amber-800 border-amber-200',
  'In Progress': 'bg-orange-50 text-orange-800 border-orange-200',
  Pending: 'bg-amber-50 text-amber-800 border-amber-200',
  Reopened: 'bg-rose-50 text-rose-700 border-rose-200',
};

export default function DuplicateWarningModal({
  matches,
  isSubmitting,
  onConfirmDifferentIssue,
  onDismissToEdit,
}: DuplicateWarningModalProps) {
  const { t, translateCategory, translateStatus, translateDepartment } = useLanguage();

  const [selectedExistingMatch, setSelectedExistingMatch] = useState<DuplicateComplaintMatch | null>(null);
  const [hydratedExisting, setHydratedExisting] = useState<Complaint | null>(null);
  const [loadingExisting, setLoadingExisting] = useState(false);

  const [showConfirmDifferent, setShowConfirmDifferent] = useState(false);
  const [confirmedSeparate, setConfirmedSeparate] = useState(false);

  const formatDate = (isoString: string) => {
    if (!isoString) return '—';
    const d = new Date(isoString);
    if (Number.isNaN(d.getTime())) return isoString;
    return d.toLocaleDateString(undefined, {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    });
  };

  const handleSelectSameIssue = async (match: DuplicateComplaintMatch) => {
    setSelectedExistingMatch(match);
    setShowConfirmDifferent(false);
    setConfirmedSeparate(false);
    setHydratedExisting(null);
    setLoadingExisting(true);
    try {
      const full = await trackComplaint(match.tracking_id);
      setHydratedExisting(full);
    } catch {
      // Keep match summary details visible even if extra hydration fails
    } finally {
      setLoadingExisting(false);
    }
  };

  const renderStatusBadge = (statusStr: string) => {
    const colorCls =
      STATUS_BADGE_COLORS[statusStr] || 'bg-slate-100 text-slate-700 border-slate-200';
    return (
      <span
        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${colorCls}`}
      >
        {translateStatus(statusStr)}
      </span>
    );
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="dup-warning-title"
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
    >
      <div className="bg-white rounded-2xl border border-amber-200 shadow-2xl w-full max-w-3xl my-8 overflow-hidden">
        {/* Top Banner */}
        <div className="bg-gradient-to-r from-amber-50 to-orange-50 border-b border-amber-200 px-6 py-5 flex items-start justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="w-11 h-11 rounded-xl bg-amber-100 border border-amber-300 text-amber-700 flex items-center justify-center shrink-0">
              {selectedExistingMatch ? (
                <ShieldCheck className="w-6 h-6 text-emerald-700" />
              ) : (
                <AlertTriangle className="w-6 h-6" />
              )}
            </div>
            <div>
              <h2
                id="dup-warning-title"
                className="text-lg sm:text-xl font-extrabold text-slate-900"
              >
                {selectedExistingMatch ? t('dupViewingTitle') : t('dupTitle')}
              </h2>
              <p className="text-xs sm:text-sm text-slate-700 mt-1">
                {selectedExistingMatch ? t('dupViewingNote') : t('dupSubtitle')}
              </p>
              {!selectedExistingMatch && matches.length > 1 && (
                <span className="inline-block mt-2 text-[11px] font-bold text-amber-800 bg-amber-100/90 border border-amber-300 px-2.5 py-0.5 rounded-full">
                  {matches.length} {t('dupMultiCount')}
                </span>
              )}
            </div>
          </div>

          <button
            type="button"
            onClick={onDismissToEdit}
            aria-label={t('dupBackToEditBtn')}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white/70 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 space-y-5 max-h-[70vh] overflow-y-auto">
          {selectedExistingMatch ? (
            /* OPTION 1 VIEW: Existing Complaint Details (No duplicate created) */
            <div className="space-y-5">
              <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-700 block">
                    {t('dupFieldId')}
                  </span>
                  <span className="text-xl font-extrabold font-mono text-gov-primary">
                    {selectedExistingMatch.tracking_id}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-slate-600">{t('dupFieldStatus')}:</span>
                  {renderStatusBadge(
                    hydratedExisting?.status || selectedExistingMatch.status
                  )}
                </div>
              </div>

              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3 text-xs">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pb-3 border-b border-slate-200">
                  <div>
                    <span className="text-slate-500 block font-medium">{t('dupFieldCategory')}</span>
                    <span className="font-bold text-slate-900">
                      {translateCategory(hydratedExisting?.category || selectedExistingMatch.category)}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block font-medium">{t('dupFieldDate')}</span>
                    <span className="font-bold text-slate-900">
                      {formatDate(hydratedExisting?.created_at || selectedExistingMatch.created_at)}
                    </span>
                  </div>
                  <div className="sm:col-span-2">
                    <span className="text-slate-500 block font-medium">{t('dupFieldLocation')}</span>
                    <span className="font-semibold text-slate-800">
                      {selectedExistingMatch.reported_location}
                    </span>
                  </div>
                  {hydratedExisting?.assigned_department_name && (
                    <div className="sm:col-span-2">
                      <span className="text-slate-500 block font-medium">{t('trackAssignedDept')}</span>
                      <span className="font-bold text-gov-primary">
                        {translateDepartment(hydratedExisting.assigned_department_name)}
                      </span>
                    </div>
                  )}
                </div>

                <div>
                  <span className="text-slate-500 block font-medium mb-1">
                    {t('dupFieldDescription')}
                  </span>
                  <p className="text-slate-800 leading-relaxed whitespace-pre-line">
                    {hydratedExisting?.description || selectedExistingMatch.description}
                  </p>
                  {(hydratedExisting?.original_description || selectedExistingMatch.original_description) && (
                    <p className="text-slate-600 mt-1.5 italic">
                      {hydratedExisting?.original_description || selectedExistingMatch.original_description}
                    </p>
                  )}
                </div>

                {loadingExisting && (
                  <p className="text-[11px] text-slate-500 italic">Loading live status updates...</p>
                )}

                {hydratedExisting?.status_history && hydratedExisting.status_history.length > 0 && (
                  <div className="pt-3 border-t border-slate-200 space-y-2">
                    <span className="text-[11px] font-bold text-slate-600 uppercase tracking-wider block">
                      {t('trackTimelineTitle')}
                    </span>
                    <div className="space-y-1.5">
                      {hydratedExisting.status_history.slice(-3).map((item, idx) => (
                        <div key={idx} className="flex items-start gap-2 text-[11px] text-slate-700">
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                          <div>
                            <span className="font-bold">{translateStatus(item.new_status)}</span>
                            {item.remarks ? ` — ${item.remarks}` : ''}
                            <span className="text-slate-400 ml-1.5">({formatDate(item.created_at)})</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2">
                <div className="flex items-center gap-2 w-full sm:w-auto">
                  <button
                    type="button"
                    onClick={() => setSelectedExistingMatch(null)}
                    className="flex-1 sm:flex-none px-4 py-2.5 rounded-xl border border-slate-300 text-slate-700 font-semibold text-xs hover:bg-slate-100 transition inline-flex items-center justify-center gap-1.5"
                  >
                    <ArrowLeft className="w-3.5 h-3.5" />
                    <span>{t('dupBackToMatchesBtn')}</span>
                  </button>
                  <button
                    type="button"
                    onClick={onDismissToEdit}
                    className="flex-1 sm:flex-none px-4 py-2.5 rounded-xl border border-slate-300 text-slate-700 font-semibold text-xs hover:bg-slate-100 transition"
                  >
                    {t('dupBackToEditBtn')}
                  </button>
                </div>

                <Link
                  href={`/track?id=${encodeURIComponent(selectedExistingMatch.tracking_id)}`}
                  className="w-full sm:w-auto bg-gov-primary hover:bg-blue-900 text-white font-bold px-5 py-2.5 rounded-xl shadow transition inline-flex items-center justify-center gap-2 text-xs sm:text-sm"
                >
                  <span>{t('dupOpenTrackerBtn')}</span>
                  <ExternalLink className="w-4 h-4" />
                </Link>
              </div>
            </div>
          ) : (
            /* MATCHING COMPLAINTS LIST + OPTIONS 1 & 2 */
            <>
              <div className="space-y-3">
                {matches.map((match) => {
                  const simPct = Math.round(match.similarity_score * 100);
                  const distLabel =
                    match.distance_in_metres !== null && match.distance_in_metres !== undefined
                      ? `${Math.round(match.distance_in_metres)}m ${t('dupDistanceAway')}`
                      : t('dupDistanceSameArea');

                  return (
                    <div
                      key={match.complaint_id || match.tracking_id}
                      className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3 hover:border-amber-300 transition"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-extrabold text-sm text-gov-primary bg-white border border-slate-200 px-2.5 py-0.5 rounded-lg">
                            {match.tracking_id}
                          </span>
                          {renderStatusBadge(match.status)}
                          <span className="text-[11px] font-bold bg-amber-100 text-amber-900 px-2 py-0.5 rounded-full">
                            {simPct}% {t('dupSimilarity')}
                          </span>
                          <span className="text-[11px] font-semibold bg-white border border-slate-200 text-slate-600 px-2 py-0.5 rounded-full">
                            {distLabel}
                          </span>
                        </div>
                        <span className="text-[11px] text-slate-500 inline-flex items-center gap-1">
                          <Calendar className="w-3.5 h-3.5" />
                          {formatDate(match.created_at)}
                        </span>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                        <div className="flex items-center gap-1.5 text-slate-700">
                          <Tag className="w-3.5 h-3.5 text-gov-primary shrink-0" />
                          <span className="text-slate-500">{t('dupFieldCategory')}:</span>
                          <span className="font-semibold text-slate-900">
                            {translateCategory(match.category)}
                          </span>
                        </div>
                        <div className="flex items-start gap-1.5 text-slate-700">
                          <MapPin className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                          <span className="font-medium text-slate-800">{match.reported_location}</span>
                        </div>
                      </div>

                      <div className="bg-white rounded-lg border border-slate-200 p-3 text-xs text-slate-800 space-y-1">
                        <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-500">
                          <FileText className="w-3.5 h-3.5" />
                          <span>{t('dupFieldDescription')}</span>
                        </div>
                        <p className="leading-relaxed">{match.description}</p>
                        {match.original_description && match.original_description !== match.description && (
                          <p className="text-slate-600 italic">{match.original_description}</p>
                        )}
                      </div>

                      <div className="flex justify-end">
                        <button
                          type="button"
                          onClick={() => handleSelectSameIssue(match)}
                          className="inline-flex items-center gap-1.5 text-xs font-bold text-gov-primary bg-blue-50 hover:bg-blue-100 border border-blue-200 px-3.5 py-2 rounded-lg transition"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          <span>{t('dupOption1Btn')} ({match.tracking_id})</span>
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* OPTION 1 vs OPTION 2 Action Area */}
              {!showConfirmDifferent ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-slate-200">
                  <button
                    type="button"
                    onClick={() => handleSelectSameIssue(matches[0])}
                    className="p-4 rounded-xl border-2 border-blue-200 bg-blue-50/70 hover:bg-blue-100/70 text-left transition space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-extrabold text-gov-primary flex items-center gap-1.5">
                        <Eye className="w-4 h-4" />
                        <span>{t('dupOption1Btn')}</span>
                      </span>
                      <ArrowRight className="w-4 h-4 text-gov-primary" />
                    </div>
                    <p className="text-[11px] text-slate-600">{t('dupOption1Sub')}</p>
                  </button>

                  <button
                    type="button"
                    onClick={() => setShowConfirmDifferent(true)}
                    className="p-4 rounded-xl border-2 border-slate-200 bg-white hover:border-amber-400 hover:bg-amber-50/40 text-left transition space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-extrabold text-slate-900 flex items-center gap-1.5">
                        <PlusCircle className="w-4 h-4 text-amber-600" />
                        <span>{t('dupOption2Btn')}</span>
                      </span>
                      <ArrowRight className="w-4 h-4 text-slate-500" />
                    </div>
                    <p className="text-[11px] text-slate-600">{t('dupOption2Sub')}</p>
                  </button>
                </div>
              ) : (
                /* OPTION 2 Explicit Confirmation Box */
                <div className="rounded-xl border border-amber-300 bg-amber-50/80 p-4 space-y-3">
                  <div>
                    <h3 className="text-sm font-extrabold text-slate-900">
                      {t('dupConfirmHeading')}
                    </h3>
                    <p className="text-xs text-slate-700 mt-1">{t('dupConfirmPrompt')}</p>
                  </div>

                  <label className="flex items-start gap-2.5 cursor-pointer bg-white p-3 rounded-lg border border-amber-200">
                    <input
                      type="checkbox"
                      checked={confirmedSeparate}
                      onChange={(e) => setConfirmedSeparate(e.target.checked)}
                      className="mt-0.5 rounded border-slate-300 text-gov-primary focus:ring-gov-primary"
                    />
                    <span className="text-xs font-semibold text-slate-800">
                      {t('dupConfirmCheckbox')}
                    </span>
                  </label>

                  <div className="flex flex-col sm:flex-row items-center justify-end gap-2.5">
                    <button
                      type="button"
                      onClick={() => {
                        setShowConfirmDifferent(false);
                        setConfirmedSeparate(false);
                      }}
                      className="w-full sm:w-auto px-4 py-2 rounded-xl border border-slate-300 bg-white text-slate-700 text-xs font-semibold hover:bg-slate-100 transition"
                    >
                      {t('dupCancelConfirmBtn')}
                    </button>
                    <button
                      type="button"
                      disabled={!confirmedSeparate || isSubmitting}
                      onClick={onConfirmDifferentIssue}
                      className="w-full sm:w-auto bg-gov-primary hover:bg-blue-900 text-white text-xs sm:text-sm font-bold px-5 py-2.5 rounded-xl shadow transition flex items-center justify-center gap-2 disabled:opacity-50"
                    >
                      {isSubmitting ? (
                        <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      ) : (
                        <CheckCircle2 className="w-4 h-4" />
                      )}
                      <span>{t('dupProceedSubmitBtn')}</span>
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
