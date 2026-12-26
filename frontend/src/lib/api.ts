import {
  Complaint,
  Department,
  AnalyticsSummary,
  WhatsAppSimResponse,
  ComplaintStatus,
  ComplaintPriority,
  DuplicateCheckResponse,
  CitizenProfile,
  CitizenOTPRequestResponse,
  CitizenOTPVerifyResponse,
} from '@/types';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export async function fetchDepartments(): Promise<Department[]> {
  const res = await fetch(`${API_BASE}/api/departments`);
  if (!res.ok) throw new Error('Failed to fetch departments');
  return res.json();
}

const FIELD_LABELS: Record<string, string> = {
  citizen_name: 'Full Name',
  citizen_phone: 'Mobile Number',
  category: 'Complaint Category',
  description: 'Detailed Problem Description',
  village_name: 'Village / Gram Panchayath',
  ward_number: 'Ward Number',
  address: 'Address / Landmark',
  pincode: 'Pincode',
};

export function extractApiErrorMessage(errorData: any, fallback: string): string {
  const detail = errorData?.detail;
  if (!detail) return fallback;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item: any) => {
        if (typeof item === 'string') return item;
        const rawField = Array.isArray(item?.loc) ? String(item.loc[item.loc.length - 1]) : '';
        const fieldLabel = FIELD_LABELS[rawField] || rawField;
        const msg = String(item?.msg || 'Invalid value').replace(/^Value error,\s*/i, '');
        return fieldLabel ? `${fieldLabel}: ${msg}` : msg;
      })
      .filter(Boolean);
    return messages.length > 0 ? messages.join(' • ') : fallback;
  }
  if (typeof detail === 'object') {
    return detail.message || JSON.stringify(detail);
  }
  return String(detail);
}

export async function checkDuplicateComplaint(data: {
  category: string;
  description: string;
  original_description?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  village_name?: string | null;
  ward_number?: string | null;
  address?: string | null;
  pincode?: string | null;
  exclude_tracking_id?: string | null;
}): Promise<DuplicateCheckResponse> {
  const res = await fetch(`${API_BASE}/api/complaints/check-duplicate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(errorData, 'Duplicate check failed'));
  }
  return res.json();
}

export async function checkComplaintDuplicates(complaintId: string): Promise<DuplicateCheckResponse> {
  const res = await fetch(`${API_BASE}/api/complaints/${encodeURIComponent(complaintId)}/duplicate-check`, {
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(errorData, 'Failed to check complaint for duplicates'));
  }
  return res.json();
}

export async function submitComplaint(data: {
  citizen_name: string;
  citizen_phone: string;
  category: string;
  description: string;
  village_name: string;
  ward_number: string;
  address: string;
  district?: string | null;
  taluk?: string | null;
  pincode?: string | null;
  landmark?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  image_url?: string | null;
  original_language?: string | null;
  original_description?: string | null;
  confirm_not_duplicate?: boolean;
}): Promise<Complaint> {
  const res = await fetch(`${API_BASE}/api/complaints`, {
    method: 'POST',
    headers: getCitizenAuthHeaders(),
    body: JSON.stringify({ ...data, source: 'web' }),
  });
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    if (res.status === 401) {
      clearCitizenSession();
    }
    throw new Error(extractApiErrorMessage(errorData, 'Failed to submit complaint'));
  }
  return res.json();
}

// ====================================================================
// Citizen Gmail OTP Authentication & My Complaints APIs
// ====================================================================

export const CITIZEN_TOKEN_KEY = 'gramseva_citizen_token';
export const CITIZEN_USER_KEY = 'gramseva_citizen_user';
export const CITIZEN_AUTH_EVENT = 'gramseva-citizen-auth-change';

export function dispatchCitizenAuthChange(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(CITIZEN_AUTH_EVENT));
  }
}

export function getCitizenToken(): string | null {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem(CITIZEN_TOKEN_KEY);
}

export function getStoredCitizenUser(): CitizenProfile | null {
  if (typeof window === 'undefined') return null;
  try {
    const raw = localStorage.getItem(CITIZEN_USER_KEY);
    return raw ? (JSON.parse(raw) as CitizenProfile) : null;
  } catch {
    return null;
  }
}

export function saveCitizenSession(token: string, citizen: CitizenProfile): void {
  if (typeof window === 'undefined') return;
  localStorage.setItem(CITIZEN_TOKEN_KEY, token);
  localStorage.setItem(CITIZEN_USER_KEY, JSON.stringify(citizen));
  dispatchCitizenAuthChange();
}

export function clearCitizenSession(): void {
  if (typeof window === 'undefined') return;
  localStorage.removeItem(CITIZEN_TOKEN_KEY);
  localStorage.removeItem(CITIZEN_USER_KEY);
  dispatchCitizenAuthChange();
}

export function getCitizenAuthHeaders(): Record<string, string> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  const token = getCitizenToken();
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
}

export async function requestCitizenOtp(data: {
  mode: 'register' | 'login';
  email: string;
  full_name?: string;
  phone?: string;
}): Promise<CitizenOTPRequestResponse> {
  const res = await fetch(`${API_BASE}/api/auth/citizen/request-otp`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Failed to send verification OTP'));
  }
  return res.json();
}

export async function verifyCitizenOtp(data: {
  email: string;
  otp: string;
}): Promise<CitizenOTPVerifyResponse> {
  const res = await fetch(`${API_BASE}/api/auth/citizen/verify-otp`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Invalid or expired OTP'));
  }
  const result: CitizenOTPVerifyResponse = await res.json();
  saveCitizenSession(result.access_token, result.citizen);
  return result;
}

export async function fetchCitizenProfile(): Promise<CitizenProfile | null> {
  const token = getCitizenToken();
  if (!token) return null;
  try {
    const res = await fetch(`${API_BASE}/api/auth/citizen/me`, {
      headers: getCitizenAuthHeaders(),
    });
    if (!res.ok) {
      if (res.status === 401 || res.status === 403) {
        clearCitizenSession();
      }
      return null;
    }
    const data = await res.json();
    if (data?.citizen) {
      saveCitizenSession(token, data.citizen);
      return data.citizen;
    }
    return null;
  } catch {
    return getStoredCitizenUser();
  }
}

export async function logoutCitizen(): Promise<void> {
  try {
    await fetch(`${API_BASE}/api/auth/citizen/logout`, { method: 'POST' });
  } catch {
    // Ignore network error during logout cleanup
  } finally {
    clearCitizenSession();
  }
}

export async function fetchMyComplaints(): Promise<Complaint[]> {
  const res = await fetch(`${API_BASE}/api/complaints/mine`, {
    headers: getCitizenAuthHeaders(),
  });
  if (!res.ok) {
    if (res.status === 401) {
      clearCitizenSession();
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Failed to load your complaints'));
  }
  return res.json();
}

export async function uploadImage(file: File, folder: string = 'gramseva_complaints'): Promise<{
  url: string;
  public_id?: string;
  filename?: string;
  format?: string;
  provider: 'cloudinary' | 'local';
  size: number;
}> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('folder', folder);

  const res = await fetch(`${API_BASE}/api/upload`, {
    method: 'POST',
    body: formData,
  });

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(errorData, 'Failed to upload image file'));
  }

  return res.json();
}

export async function trackComplaint(trackingId: string, phone?: string): Promise<Complaint> {
  const params = new URLSearchParams();
  if (phone) params.set('phone', phone);
  const url = `${API_BASE}/api/complaints/track/${encodeURIComponent(trackingId)}?${params.toString()}`;
  const res = await fetch(url);
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(errorData, 'Complaint not found'));
  }
  return res.json();
}

export async function fetchComplaints(params?: {
  search?: string;
  category?: string;
  department?: string;
  status?: string;
  source?: string;
  priority?: string;
  sort_by?: string;
}): Promise<Complaint[]> {
  const query = new URLSearchParams();
  if (params?.search) query.set('search', params.search);
  if (params?.category && params.category !== 'All') query.set('category', params.category);
  if (params?.department && params.department !== 'All') query.set('department', params.department);
  if (params?.status && params.status !== 'All') query.set('status', params.status);
  if (params?.source && params.source !== 'All') query.set('source', params.source);
  if (params?.priority && params.priority !== 'All') query.set('priority', params.priority);
  if (params?.sort_by) query.set('sort_by', params.sort_by);

  const res = await fetch(`${API_BASE}/api/complaints?${query.toString()}`);
  if (!res.ok) throw new Error('Failed to fetch complaints');
  return res.json();
}

export async function fetchComplaintById(id: string): Promise<Complaint> {
  const res = await fetch(`${API_BASE}/api/complaints/${id}`);
  if (!res.ok) throw new Error('Failed to load complaint');
  return res.json();
}

export async function updateComplaintStatus(
  id: string,
  data: {
    status: ComplaintStatus;
    remarks?: string;
    rejection_reason?: string;
    proof_url?: string;
    updated_by_name?: string;
    notify_citizen?: boolean;
  }
): Promise<Complaint> {
  const res = await fetch(`${API_BASE}/api/complaints/${id}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Failed to update status'));
  }
  return res.json();
}

export async function assignComplaint(
  id: string,
  data: {
    department_id: string;
    department_name: string;
    officer_name?: string;
    notes?: string;
    assigned_by_name?: string;
    notify_citizen?: boolean;
  }
): Promise<Complaint> {
  const res = await fetch(`${API_BASE}/api/complaints/${id}/assign`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Failed to assign complaint'));
  }
  return res.json();
}

export async function overrideAI(
  id: string,
  data: {
    category?: string;
    priority?: ComplaintPriority;
    department?: string;
    summary?: string;
  }
): Promise<Complaint> {
  const res = await fetch(`${API_BASE}/api/complaints/${id}/ai-override`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Failed to override AI recommendation'));
  }
  return res.json();
}

export async function fetchAnalytics(): Promise<AnalyticsSummary> {
  const res = await fetch(`${API_BASE}/api/analytics/summary`);
  if (!res.ok) throw new Error('Failed to fetch analytics');
  return res.json();
}

export function getExportCsvUrl(): string {
  return `${API_BASE}/api/analytics/export-csv`;
}

export async function simulateWhatsApp(data: {
  phone_number: string;
  message_text: string;
  media_url?: string | null;
  language?: 'en' | 'kn';
  latitude?: number | null;
  longitude?: number | null;
  location_name?: string | null;
  location_address?: string | null;
}): Promise<WhatsAppSimResponse> {
  const res = await fetch(`${API_BASE}/api/whatsapp/simulate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Failed in WhatsApp simulation'));
  }
  return res.json();
}

export async function simulateWhatsAppVoice(
  audioBlob: Blob,
  phoneNumber: string,
  languageHint: string = 'auto'
): Promise<WhatsAppSimResponse & { language?: string; transcript?: string; english_translation?: string }> {
  const formData = new FormData();
  const ext = audioBlob.type.includes('ogg') ? 'ogg' : 'webm';
  formData.append('file', audioBlob, `voice_note.${ext}`);
  formData.append('phone_number', phoneNumber);
  formData.append('language_hint', languageHint);

  const res = await fetch(`${API_BASE}/api/whatsapp/simulate-voice`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Failed to process WhatsApp voice note'));
  }
  return res.json();
}

export interface TranscribeAudioResult {
  success: boolean;
  original_transcript: string;
  english_translation: string;
  detected_language: string;
  provider: string;
  extracted_category?: string | null;
  extracted_priority?: string | null;
  extracted_department?: string | null;
  extracted_summary?: string | null;
  fallback_required?: boolean;
  message?: string | null;
}

export async function transcribeAudio(
  audioBlob: Blob,
  languageHint: string = 'auto',
  extractComplaint: boolean = false
): Promise<TranscribeAudioResult> {
  const formData = new FormData();
  const ext = audioBlob.type.includes('ogg') ? 'ogg' : 'webm';
  formData.append('file', audioBlob, `complaint_voice.${ext}`);
  formData.append('language_hint', languageHint);
  formData.append('extract_complaint', String(extractComplaint));

  const res = await fetch(`${API_BASE}/api/ai/transcribe`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Speech transcription failed'));
  }
  return res.json();
}

export async function testAIClassify(description: string, category: string = 'Other public issues') {
  const res = await fetch(`${API_BASE}/api/ai/classify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ description, category }),
  });
  if (!res.ok) throw new Error('Failed to run AI classification');
  return res.json();
}

// ====================================================================
// Administrator Authentication & Security APIs
// ====================================================================

function getAuthHeaders(): Record<string, string> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('gramseva_admin_token');
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
  }
  return headers;
}

export interface CaptchaResponse {
  captcha_id: string;
  captcha_image: string;
  length: number;
}

export async function fetchCaptcha(): Promise<CaptchaResponse> {
  const res = await fetch(`${API_BASE}/api/auth/captcha`);
  if (!res.ok) throw new Error('Failed to load CAPTCHA verification');
  return res.json();
}

export interface AdminLoginStageAResponse {
  stage: string;
  challenge_id: string;
  email: string;
  masked_email: string;
  expires_in_minutes: number;
  dev_verification_url?: string | null;
  message: string;
}

export interface AdminVerifiedSessionResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: {
    id: string;
    email: string;
    name: string;
    role: 'primary_admin' | 'main_admin' | 'department_officer' | 'admin';
    department_id?: string;
    department_name: string;
    department_code?: string;
    employee_id?: string;
    status: 'active' | 'suspended' | 'pending_approval';
    last_login_at?: string;
  };
}

export async function adminLogin(
  email: string, 
  password: string, 
  role?: string,
  captcha_id?: string,
  captcha_code?: string
): Promise<any> {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ 
      email, 
      password, 
      role, 
      captcha_id, 
      captcha_code 
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(extractApiErrorMessage(err, 'Authentication failed. Please verify credentials.'));
  }
  return res.json();
}

export interface RegisterOfficerPayload {
  full_name: string;
  employee_id: string;
  email: string;
  password: string;
  department_id: string;
  department_name: string;
  department_code: string;
}

export async function registerDepartmentOfficer(payload: RegisterOfficerPayload): Promise<any> {
  const res = await fetch(`${API_BASE}/api/auth/register-officer`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to register officer.');
  }
  return res.json();
}

export async function verifyOfficerEmail(token: string): Promise<any> {
  const res = await fetch(`${API_BASE}/api/auth/verify-officer-email?token=${encodeURIComponent(token)}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Officer verification failed or link expired.');
  }
  return res.json();
}

export async function fetchDepartmentOfficers(): Promise<any[]> {
  const res = await fetch(`${API_BASE}/api/auth/department-officers`, {
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to fetch department officers.');
  }
  return res.json();
}

export async function approveDepartmentOfficer(officerId: string): Promise<any> {
  const res = await fetch(`${API_BASE}/api/auth/department-officers/${officerId}/approve`, {
    method: 'POST',
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to approve officer.');
  }
  return res.json();
}

export async function deactivateDepartmentOfficer(officerId: string): Promise<any> {
  const res = await fetch(`${API_BASE}/api/auth/department-officers/${officerId}/deactivate`, {
    method: 'POST',
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update officer status.');
  }
  return res.json();
}

export async function verifyAdminChallenge(token: string): Promise<AdminVerifiedSessionResponse> {
  const res = await fetch(`${API_BASE}/api/auth/verify-challenge`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Verification failed or link has expired.');
  }
  return res.json();
}

export async function resendAdminChallenge(email: string): Promise<{ status: string; message: string; dev_verification_url?: string }> {
  const res = await fetch(`${API_BASE}/api/auth/resend-challenge`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to resend verification email.');
  }
  return res.json();
}

export async function fetchAdminProfile(): Promise<{ authenticated: boolean; verified: boolean; user: any }> {
  const res = await fetch(`${API_BASE}/api/auth/me`, {
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    throw new Error('Session invalid or expired');
  }
  return res.json();
}

export async function requestPasswordReset(email: string): Promise<{ status: string; message: string; dev_reset_url?: string }> {
  const res = await fetch(`${API_BASE}/api/auth/forgot-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to request password reset.');
  }
  return res.json();
}

export async function executePasswordReset(token: string, password: string): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/api/auth/reset-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Password reset failed.');
  }
  return res.json();
}

export async function validateAdminInvitation(token: string): Promise<{
  email: string;
  full_name: string;
  role: string;
  department_name: string;
  department_code?: string;
  employee_id?: string;
  invited_by: string;
}> {
  const res = await fetch(`${API_BASE}/api/auth/invitation?token=${encodeURIComponent(token)}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Invitation is invalid or has expired.');
  }
  return res.json();
}

export async function acceptAdminInvitation(token: string, password: string, fullName?: string): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/api/auth/accept-invitation`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, password, full_name: fullName }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to accept invitation.');
  }
  return res.json();
}

export async function fetchAdministrators(): Promise<{
  administrators: Array<{
    id: string;
    email: string;
    full_name: string;
    role: string;
    department_name: string;
    status: string;
    last_login_at?: string;
    created_at: string;
  }>;
  invitations: Array<{
    id: string;
    email: string;
    full_name: string;
    role: string;
    department_name: string;
    invited_by: string;
    expires_at: string;
    created_at: string;
    is_active: boolean;
  }>;
  current_user_role: string;
}> {
  const res = await fetch(`${API_BASE}/api/auth/administrators`, {
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to fetch administrators.');
  }
  return res.json();
}

export async function inviteAdministrator(data: {
  email: string;
  full_name: string;
  role: string;
  department_name?: string;
  department_code?: string;
  employee_id?: string;
}): Promise<{ status: string; message: string; dev_invite_url?: string }> {
  const res = await fetch(`${API_BASE}/api/auth/invite-admin`, {
    method: 'POST',
    headers: getAuthHeaders(),
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to invite administrator.');
  }
  return res.json();
}

export async function suspendAdministrator(adminId: string): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/api/auth/administrators/${adminId}/suspend`, {
    method: 'POST',
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to suspend administrator.');
  }
  return res.json();
}

export async function reactivateAdministrator(adminId: string): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/api/auth/administrators/${adminId}/reactivate`, {
    method: 'POST',
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to reactivate administrator.');
  }
  return res.json();
}

export async function revokeInvitation(invitationId: string): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/api/auth/invitations/${invitationId}`, {
    method: 'DELETE',
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to revoke invitation.');
  }
  return res.json();
}

export async function fetchAuditLogs(limit: number = 30): Promise<any[]> {
  const res = await fetch(`${API_BASE}/api/auth/audit-logs?limit=${limit}`, {
    headers: getAuthHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to fetch audit logs.');
  }
  return res.json();
}
