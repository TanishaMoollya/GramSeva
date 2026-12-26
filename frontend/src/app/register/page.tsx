'use client';

import React, { useState, useEffect, Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { 
  FileText, 
  MapPin, 
  Upload, 
  CheckCircle2, 
  Sparkles, 
  AlertCircle, 
  ArrowRight,
  Phone,
  User,
  Navigation,
  Check,
  Building,
  Search,
  X,
  Mic,
  MicOff,
  Crosshair,
  ExternalLink,
  Info,
  ShieldCheck,
  Lock
} from 'lucide-react';
import ComplaintMap from '@/components/ComplaintMap';
import ImageUpload from '@/components/ImageUpload';
import VoiceInputButton from '@/components/VoiceInputButton';
import DuplicateWarningModal from '@/components/DuplicateWarningModal';
import MyComplaintsList from '@/components/MyComplaintsList';
import {
  checkDuplicateComplaint,
  fetchCitizenProfile,
  getStoredCitizenUser,
  submitComplaint,
  testAIClassify,
} from '@/lib/api';
import { KARNATAKA_DISTRICTS } from '@/data/karnatakaLocations';
import { useLanguage } from '@/i18n/LanguageContext';
import { CitizenProfile, DuplicateComplaintMatch } from '@/types';

const COMPLAINT_DRAFT_STORAGE_KEY = 'gramseva_complaint_draft';

const CATEGORIES = [
  'Streetlight issues',
  'Garbage collection',
  'Potholes and road damage',
  'Water supply',
  'Drainage and sanitation',
  'Other public issues',
];

function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const prefillCategory = searchParams.get('category');
  const { lang, t, translateCategory, translatePriority, translateDepartment } = useLanguage();

  const [citizenUser, setCitizenUser] = useState<CitizenProfile | null>(null);
  const [checkingCitizen, setCheckingCitizen] = useState(true);
  const [draftRestored, setDraftRestored] = useState(false);
  const [myComplaintsRefresh, setMyComplaintsRefresh] = useState(0);

  const [formData, setFormData] = useState({
    citizen_name: '',
    citizen_phone: '',
    category: prefillCategory || 'Streetlight issues',
    description: '',
    image_url: '',
  });
  const [voiceMeta, setVoiceMeta] = useState<{
    originalTranscript: string;
    englishTranslation: string;
    detectedLanguage: 'kn' | 'en';
  } | null>(null);

  // Karnataka iPGRS Structured Location State
  const [selectedDistrict, setSelectedDistrict] = useState<string>('UDUPI');
  const [selectedTaluk, setSelectedTaluk] = useState<string>('ಕಾಪು / KAPU');
  const [villageGP, setVillageGP] = useState<string>('ಕಳತ್ತೂರು-ಕುತ್ಯಾರು / 108 Kalthur-KUTHYARU');
  const [wardNumber, setWardNumber] = useState<string>('Ward 1');
  const [pincode, setPincode] = useState<string>('574106');
  const [specificAddress, setSpecificAddress] = useState<string>('ಕಳತ್ತೂರು-ಕುತ್ಯಾರು, ಕಾಪು, ಉಡುಪಿ - 574106');

  // Search & Map coordinates (Default: Kaup, Udupi as in reference portal)
  const [searchLocationQuery, setSearchLocationQuery] = useState<string>('Kaup, Kapu taluku, Udupi');
  const [isSearchingLocation, setIsSearchingLocation] = useState<boolean>(false);
  const [isLocating, setIsLocating] = useState<boolean>(false);
  const [isReverseGeocoding, setIsReverseGeocoding] = useState<boolean>(false);
  const [pinAutoFilled, setPinAutoFilled] = useState<boolean>(false);
  const [customTalukOption, setCustomTalukOption] = useState<string | null>(null);
  const [isListeningVoice, setIsListeningVoice] = useState<boolean>(false);

  const [locationSelected, setLocationSelected] = useState<{ lat: number; lng: number }>({
    lat: 13.23868,
    lng: 74.74840,
  });

  const [pinDetected, setPinDetected] = useState({
    district: 'Udupi',
    taluk: 'Kapu taluku',
    village: 'Kaup',
    pincode: '574106',
  });

  const [aiPreview, setAiPreview] = useState<any>(null);
  const [isClassifying, setIsClassifying] = useState(false);
  const [isCheckingDuplicate, setIsCheckingDuplicate] = useState(false);
  const [duplicateMatches, setDuplicateMatches] = useState<DuplicateComplaintMatch[] | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submissionSuccess, setSubmissionSuccess] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{
    citizen_name?: string;
    citizen_phone?: string;
    description?: string;
    villageGP?: string;
    wardNumber?: string;
    pincode?: string;
    specificAddress?: string;
  }>({});

  useEffect(() => {
    if (prefillCategory && CATEGORIES.includes(prefillCategory)) {
      setFormData((prev) => ({ ...prev, category: prefillCategory }));
    }
  }, [prefillCategory]);

  // Restore saved draft from sessionStorage & verify Citizen Auth session
  useEffect(() => {
    let mounted = true;

    if (typeof window !== 'undefined') {
      try {
        const rawDraft = sessionStorage.getItem(COMPLAINT_DRAFT_STORAGE_KEY);
        if (rawDraft) {
          const draft = JSON.parse(rawDraft);
          if (draft.formData) {
            setFormData((prev) => ({
              ...prev,
              category: draft.formData.category || prev.category,
              description: draft.formData.description || '',
              image_url: draft.formData.image_url || '',
            }));
          }
          if (draft.voiceMeta) setVoiceMeta(draft.voiceMeta);
          if (draft.selectedDistrict) setSelectedDistrict(draft.selectedDistrict);
          if (draft.selectedTaluk) setSelectedTaluk(draft.selectedTaluk);
          if (draft.villageGP) setVillageGP(draft.villageGP);
          if (draft.wardNumber) setWardNumber(draft.wardNumber);
          if (draft.pincode !== undefined) setPincode(draft.pincode);
          if (draft.specificAddress) setSpecificAddress(draft.specificAddress);
          if (draft.locationSelected) setLocationSelected(draft.locationSelected);
          if (draft.pinDetected) setPinDetected(draft.pinDetected);
          if (draft.searchLocationQuery) setSearchLocationQuery(draft.searchLocationQuery);
          if (draft.customTalukOption) setCustomTalukOption(draft.customTalukOption);
          setDraftRestored(true);
        }
      } catch {
        // Ignore malformed draft
      }
    }

    const cached = getStoredCitizenUser();
    if (cached && mounted) {
      setCitizenUser(cached);
      setFormData((prev) => ({
        ...prev,
        citizen_name: cached.full_name,
        citizen_phone: cached.phone,
      }));
    }

    fetchCitizenProfile()
      .then((verified) => {
        if (!mounted) return;
        setCitizenUser(verified);
        if (verified) {
          setFormData((prev) => ({
            ...prev,
            citizen_name: verified.full_name,
            citizen_phone: verified.phone,
          }));
        }
      })
      .finally(() => {
        if (mounted) setCheckingCitizen(false);
      });

    return () => {
      mounted = false;
    };
  }, []);

  const saveDraftAndRedirectToLogin = () => {
    if (typeof window !== 'undefined') {
      try {
        sessionStorage.setItem(
          COMPLAINT_DRAFT_STORAGE_KEY,
          JSON.stringify({
            formData: {
              category: formData.category,
              description: formData.description,
              image_url: formData.image_url,
            },
            voiceMeta,
            selectedDistrict,
            selectedTaluk,
            villageGP,
            wardNumber,
            pincode,
            specificAddress,
            locationSelected,
            pinDetected,
            searchLocationQuery,
            customTalukOption,
          })
        );
      } catch {
        // Ignore storage quota errors
      }
    }
    router.push('/login?next=/register');
  };

  // Normalize common Karnataka place-name spelling variations for dropdown sync
  const normalizeKarnatakaPlace = (value: string): string => {
    const cleaned = value
      .toLowerCase()
      .replace(/\b(district|dist|taluku|taluk|tehsil|subdivision|city|town)\b/g, '')
      .replace(/[^a-z\s]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();

    const aliases: Record<string, string> = {
      kaup: 'kapu',
      bangalore: 'bengaluru',
      mangalore: 'mangaluru',
      mysore: 'mysuru',
      hubli: 'hubballi',
      belgaum: 'belagavi',
      gulbarga: 'kalaburagi',
      bijapur: 'vijayapura',
      bellary: 'ballari',
      shimoga: 'shivamogga',
      tumkur: 'tumakuru',
      chikmagalur: 'chikkamagaluru',
    };

    return cleaned
      .split(' ')
      .map((w) => aliases[w] || w)
      .join(' ')
      .trim();
  };

  // Reverse Geocoding with OpenStreetMap Nominatim — auto-fills all editable location fields
  const reverseGeocode = async (lat: number, lng: number) => {
    setIsReverseGeocoding(true);
    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lng}&format=json&addressdetails=1&accept-language=en`
      );
      if (res.ok) {
        const data = await res.json();
        const addr = data.address || {};

        const rawDist = addr.state_district || addr.district || addr.county || addr.city || '';
        const rawTaluk =
          addr.county || addr.municipality || addr.subdistrict || addr.town || addr.suburb || '';
        const detectedVillage =
          addr.village ||
          addr.hamlet ||
          addr.suburb ||
          addr.neighbourhood ||
          addr.residential ||
          addr.quarter ||
          addr.town ||
          addr.city ||
          '';
        const detectedPin = (addr.postcode || '').replace(/\D/g, '').slice(0, 6);

        const cleanDistDisplay = rawDist.replace(/\b(district|dist)\b/gi, '').trim();
        const cleanTalukDisplay = rawTaluk.replace(/\b(taluku|taluk|tehsil|subdivision)\b/gi, '').trim();

        setPinDetected({
          district: cleanDistDisplay || rawDist || 'Udupi',
          taluk: rawTaluk || 'Kapu taluku',
          village: detectedVillage || 'Kaup',
          pincode: detectedPin || pincode || '574106',
        });

        // 1. Auto-fill District & Taluk dropdowns
        const normDist = normalizeKarnatakaPlace(rawDist);
        const normCity = normalizeKarnatakaPlace(addr.city || addr.state_district || '');
        const distMatch = KARNATAKA_DISTRICTS.find((d) => {
          const dNorm = normalizeKarnatakaPlace(d.nameEn);
          return (
            dNorm === normDist ||
            (normDist && (normDist.includes(dNorm) || dNorm.includes(normDist))) ||
            (normCity && (normCity.includes(dNorm) || dNorm.includes(normCity))) ||
            d.id.toLowerCase() === normDist
          );
        });

        const normTaluk = normalizeKarnatakaPlace(rawTaluk);
        if (distMatch) {
          setSelectedDistrict(distMatch.id);
          const talukMatch = distMatch.taluks.find((tLabel) => {
            const tEnglish = tLabel.split('/').pop() || tLabel;
            const tNorm = normalizeKarnatakaPlace(tEnglish);
            return (
              tNorm === normTaluk ||
              (normTaluk && (tNorm.includes(normTaluk) || normTaluk.includes(tNorm)))
            );
          });
          if (talukMatch) {
            setCustomTalukOption(null);
            setSelectedTaluk(talukMatch);
          } else if (cleanTalukDisplay) {
            setCustomTalukOption(cleanTalukDisplay);
            setSelectedTaluk(cleanTalukDisplay);
          } else if (distMatch.taluks.length > 0) {
            setCustomTalukOption(null);
            setSelectedTaluk(distMatch.taluks[0]);
          }
        } else if (cleanTalukDisplay) {
          setCustomTalukOption(cleanTalukDisplay);
          setSelectedTaluk(cleanTalukDisplay);
        }

        // 2. Auto-fill editable Village / Gram Panchayath
        if (detectedVillage) {
          setVillageGP(detectedVillage);
          clearFieldError('villageGP');
        }

        // 3. Auto-fill editable Ward if Nominatim explicitly reports one
        const wardSource = `${addr.quarter || ''} ${addr.neighbourhood || ''} ${addr.suburb || ''} ${data.display_name || ''}`;
        const wardMatch = wardSource.match(/\bward\s*(?:no\.?|number)?\s*[-:#]?\s*([a-z0-9]+)/i);
        if (wardMatch && wardMatch[1]) {
          setWardNumber(`Ward ${wardMatch[1].toUpperCase()}`);
          clearFieldError('wardNumber');
        }

        // 4. Auto-fill editable Pincode
        if (detectedPin) {
          setPincode(detectedPin);
          clearFieldError('pincode');
        }

        // 5. Auto-fill editable Address / Landmark
        const addressParts = [
          addr.house_number,
          addr.road || addr.amenity || addr.building,
          addr.neighbourhood || addr.hamlet || addr.suburb,
          detectedVillage,
          cleanTalukDisplay,
          cleanDistDisplay,
        ]
          .map((p) => (p ? String(p).trim() : ''))
          .filter(Boolean);
        const uniqueAddrParts = Array.from(new Set(addressParts));
        let builtAddress = uniqueAddrParts.join(', ');
        if (!builtAddress && data.display_name) {
          builtAddress = data.display_name.split(',').slice(0, 4).join(', ').trim();
        }
        if (builtAddress) {
          const finalAddr = detectedPin && !builtAddress.includes(detectedPin)
            ? `${builtAddress} - ${detectedPin}`
            : builtAddress;
          setSpecificAddress(finalAddr);
          clearFieldError('specificAddress');
        }

        setPinAutoFilled(true);

        if (data.display_name) {
          const parts = data.display_name.split(',');
          setSearchLocationQuery(parts.slice(0, 3).join(', ').trim());
        }
      }
    } catch (e) {
      console.warn('Reverse geocoding error:', e);
    } finally {
      setIsReverseGeocoding(false);
    }
  };

  // Handle Location click or drag on Map
  const handleMapLocationSelect = (coords: { lat: number; lng: number }) => {
    setLocationSelected(coords);
    reverseGeocode(coords.lat, coords.lng);
  };

  // Search Location via Forward Geocoding
  const handleSearchLocation = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!searchLocationQuery.trim()) return;

    setIsSearchingLocation(true);
    try {
      const q = `${searchLocationQuery}, Karnataka, India`;
      const res = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(q)}&limit=1`
      );
      if (res.ok) {
        const data = await res.json();
        if (data && data.length > 0) {
          const lat = parseFloat(data[0].lat);
          const lng = parseFloat(data[0].lon);
          const coords = { lat, lng };
          setLocationSelected(coords);
          reverseGeocode(lat, lng);
        } else {
          alert('Location not found. Please try entering a known town, taluk, or landmark.');
        }
      }
    } catch (err: any) {
      alert('Error searching location: ' + err.message);
    } finally {
      setIsSearchingLocation(false);
    }
  };

  // Browser GPS Geolocation Button
  const handleUseCurrentLocation = () => {
    if ('geolocation' in navigator) {
      setIsLocating(true);
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const coords = { lat: pos.coords.latitude, lng: pos.coords.longitude };
          setLocationSelected(coords);
          reverseGeocode(coords.lat, coords.lng);
          setIsLocating(false);
        },
        (err) => {
          setIsLocating(false);
          alert('Could not retrieve browser geolocation: ' + err.message);
        },
        { enableHighAccuracy: true, timeout: 10000 }
      );
    } else {
      alert('Geolocation is not supported by your browser.');
    }
  };

  // District dropdown change handler
  const handleDistrictChange = (distId: string) => {
    setSelectedDistrict(distId);
    setCustomTalukOption(null);
    const d = KARNATAKA_DISTRICTS.find((item) => item.id === distId);
    if (d && d.taluks.length > 0) {
      setSelectedTaluk(d.taluks[0]);
    }
  };

  // Speech to Text input for Address
  const handleToggleVoiceInput = () => {
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert('Voice dictation is not supported in this browser. Please type the address.');
      return;
    }

    if (isListeningVoice) {
      setIsListeningVoice(false);
      return;
    }

    try {
      const recognition = new SpeechRecognition();
      recognition.lang = 'kn-IN'; // Kannada primary with automatic English detection
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;

      recognition.onstart = () => setIsListeningVoice(true);
      recognition.onend = () => setIsListeningVoice(false);
      recognition.onerror = () => setIsListeningVoice(false);

      recognition.onresult = (event: any) => {
        const transcript = event.results[0][0].transcript;
        setSpecificAddress((prev) => (prev ? `${prev}, ${transcript}` : transcript));
      };

      recognition.start();
    } catch (e: any) {
      console.warn('Voice recognition error:', e);
      setIsListeningVoice(false);
    }
  };

  // Optional AI Classification Preview
  const handleRunAiAnalysis = async () => {
    if (formData.description.trim().length < 10) {
      alert('Please enter at least 10 characters in the description first.');
      return;
    }
    setIsClassifying(true);
    try {
      const res = await testAIClassify(formData.description, formData.category);
      setAiPreview(res);
    } catch (e: any) {
      console.warn('AI preview note:', e.message);
    } finally {
      setIsClassifying(false);
    }
  };

  const clearFieldError = (field: keyof typeof fieldErrors) => {
    setFieldErrors((prev) => {
      if (!prev[field]) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  };

  const INVALID_NAME_CHAR_REGEX = new RegExp("[^\\p{L}\\p{M}\\s.'-]", 'gu');
  const LETTER_REGEX = new RegExp('\\p{L}', 'gu');

  const validateNameValue = (name: string): string | undefined => {
    const trimmed = name.trim();
    if (!trimmed) return t('errNameRequired');
    if (new RegExp("[^\\p{L}\\p{M}\\s.'-]", 'u').test(trimmed)) {
      return t('errNameInvalidChars');
    }
    const letterMatches = trimmed.match(LETTER_REGEX) || [];
    if (letterMatches.length < 2) {
      return t('errNameMinLen');
    }
    return undefined;
  };

  const validatePhoneDigits = (digits: string): string | undefined => {
    if (!digits) return t('errPhoneRequired');
    if (!/^\d{10}$/.test(digits)) {
      return `${t('errPhoneExact10')} (${digits.length}/10)`;
    }
    return undefined;
  };

  const handleNameChange = (rawValue: string) => {
    const sanitized = rawValue.replace(INVALID_NAME_CHAR_REGEX, '');
    setFormData((prev) => ({ ...prev, citizen_name: sanitized }));

    if (rawValue !== sanitized) {
      setFieldErrors((prev) => ({
        ...prev,
        citizen_name: t('errNameNoNumbers'),
      }));
    } else {
      const err = sanitized.trim() ? validateNameValue(sanitized) : undefined;
      if (!err) {
        clearFieldError('citizen_name');
      }
    }
  };

  const handlePhoneChange = (rawValue: string) => {
    const digitsOnly = rawValue.replace(/\D/g, '');
    const cappedDigits = digitsOnly.slice(0, 10);
    setFormData((prev) => ({
      ...prev,
      citizen_phone: cappedDigits ? `+91${cappedDigits}` : '',
    }));

    if (rawValue !== digitsOnly) {
      setFieldErrors((prev) => ({
        ...prev,
        citizen_phone: t('errPhoneDigitsOnly'),
      }));
    } else if (digitsOnly.length > 10) {
      setFieldErrors((prev) => ({
        ...prev,
        citizen_phone: t('errPhoneMaxLen'),
      }));
    } else if (cappedDigits.length === 10 || cappedDigits.length === 0) {
      clearFieldError('citizen_phone');
    } else {
      if (fieldErrors.citizen_phone) {
        clearFieldError('citizen_phone');
      }
    }
  };

  const buildSubmissionPayload = (phoneDigits: string, confirmNotDuplicate: boolean = false) => {
    const distObj = KARNATAKA_DISTRICTS.find((d) => d.id === selectedDistrict);
    const districtName = distObj ? distObj.nameEn : selectedDistrict;

    const hasKannada = /[\u0C80-\u0CFF]/.test(formData.description);
    const origLang = voiceMeta?.detectedLanguage || (hasKannada ? 'kn' : 'en');
    const origDesc = voiceMeta?.originalTranscript || (hasKannada ? formData.description.trim() : null);

    return {
      citizen_name: formData.citizen_name.trim(),
      citizen_phone: `+91${phoneDigits}`,
      category: formData.category,
      description: formData.description.trim(),
      village_name: villageGP.trim() || 'Gram Panchayat',
      ward_number: wardNumber.trim() || 'Ward 1',
      address: specificAddress.trim() || `${villageGP}, ${selectedTaluk}, ${districtName}`,
      district: districtName,
      taluk: selectedTaluk,
      pincode: pincode.trim(),
      landmark: specificAddress.trim(),
      latitude: locationSelected.lat,
      longitude: locationSelected.lng,
      image_url: formData.image_url || null,
      original_language: origLang,
      original_description: origDesc,
      confirm_not_duplicate: confirmNotDuplicate,
    };
  };

  const executeFinalSubmit = async (confirmNotDuplicate: boolean = false) => {
    const phoneDigits = formData.citizen_phone.replace(/^\+91/, '').replace(/\D/g, '');
    setIsSubmitting(true);
    setErrorMsg(null);
    try {
      const payload = buildSubmissionPayload(phoneDigits, confirmNotDuplicate);
      const result = await submitComplaint(payload);
      if (typeof window !== 'undefined') {
        sessionStorage.removeItem(COMPLAINT_DRAFT_STORAGE_KEY);
      }
      setDuplicateMatches(null);
      setMyComplaintsRefresh((n) => n + 1);
      setSubmissionSuccess(result);
    } catch (err: any) {
      setDuplicateMatches(null);
      setErrorMsg(err.message || 'Failed to submit grievance. Please verify fields and try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  // Submit Grievance (gates on Citizen Auth, then runs Duplicate Check before creating record)
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (!citizenUser) {
      saveDraftAndRedirectToLogin();
      return;
    }

    const phoneDigits = formData.citizen_phone.replace(/^\+91/, '').replace(/\D/g, '');
    const nextErrors: typeof fieldErrors = {};

    const nameErr = validateNameValue(formData.citizen_name);
    if (nameErr) nextErrors.citizen_name = nameErr;

    const phoneErr = validatePhoneDigits(phoneDigits);
    if (phoneErr) nextErrors.citizen_phone = phoneErr;

    if (formData.description.trim().length < 10) {
      nextErrors.description = t('errDescMinLen');
    }
    if (villageGP.trim().length < 2) {
      nextErrors.villageGP = t('errVillageRequired');
    }
    if (!wardNumber.trim()) {
      nextErrors.wardNumber = t('errWardRequired');
    }
    if (pincode.trim() && !/^\d{6}$/.test(pincode.trim())) {
      nextErrors.pincode = t('errPincodeInvalid');
    }
    if (specificAddress.trim().length < 3) {
      nextErrors.specificAddress = t('errAddressRequired');
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors);
      const firstFieldIdMap: Record<string, string> = {
        citizen_name: 'field-citizen-name',
        citizen_phone: 'field-citizen-phone',
        description: 'field-description',
        villageGP: 'field-village-gp',
        wardNumber: 'field-ward-number',
        pincode: 'field-pincode',
        specificAddress: 'field-specific-address',
      };
      const firstKey = Object.keys(nextErrors)[0];
      const targetEl = document.getElementById(firstFieldIdMap[firstKey]);
      if (targetEl) {
        targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
        targetEl.focus();
      }
      return;
    }

    setFieldErrors({});
    setIsCheckingDuplicate(true);

    try {
      const payload = buildSubmissionPayload(phoneDigits, false);
      const dupResult = await checkDuplicateComplaint({
        category: payload.category,
        description: payload.description,
        original_description: payload.original_description,
        latitude: payload.latitude,
        longitude: payload.longitude,
        village_name: payload.village_name,
        ward_number: payload.ward_number,
        address: payload.address,
        pincode: payload.pincode,
      });

      if (dupResult.duplicate_found && dupResult.matching_complaints.length > 0) {
        setDuplicateMatches(dupResult.matching_complaints);
        setIsCheckingDuplicate(false);
        return;
      }
    } catch (dupErr) {
      // Never block citizen grievance submission if duplicate pre-check fails
      console.warn('Duplicate pre-check fallback:', dupErr);
    } finally {
      setIsCheckingDuplicate(false);
    }

    await executeFinalSubmit(false);
  };

  const activeDistrictObj = KARNATAKA_DISTRICTS.find((d) => d.id === selectedDistrict);
  const currentTaluks = activeDistrictObj
    ? customTalukOption && !activeDistrictObj.taluks.includes(customTalukOption)
      ? [customTalukOption, ...activeDistrictObj.taluks]
      : activeDistrictObj.taluks
    : customTalukOption
    ? [customTalukOption]
    : [];

  return (
    <div className="py-12 bg-slate-50 min-h-screen">
      <div className="max-w-5xl mx-auto px-4 sm:px-8">
        {/* Header Breadcrumbs */}
        <div className="mb-6">
          <div className="flex items-center gap-2 text-xs text-slate-500 mb-2">
            <Link href="/" className="hover:text-gov-primary">{t('navHome')}</Link>
            <span>/</span>
            <span className="text-slate-800 font-semibold">{t('regBreadcrumb')}</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
            {t('regTitle')}
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            {t('regSub')}
          </p>
        </div>

        {/* Citizen Authentication Gate / My Complaints Panel */}
        {!checkingCitizen && !citizenUser && !submissionSuccess && (
          <div className="mb-6 p-5 rounded-2xl bg-amber-50 border border-amber-200 flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-sm">
            <div className="space-y-1">
              <div className="flex items-center gap-2 text-amber-900 font-extrabold text-sm">
                <Lock className="w-4 h-4 text-amber-700" />
                <span>{t('citGateTitle')}</span>
              </div>
              <p className="text-xs text-amber-800 leading-relaxed">{t('citGateSub')}</p>
            </div>
            <button
              type="button"
              onClick={saveDraftAndRedirectToLogin}
              className="shrink-0 bg-gov-primary hover:bg-blue-900 text-white font-bold px-5 py-2.5 rounded-xl text-xs shadow transition inline-flex items-center justify-center gap-2"
            >
              <span>{t('citGateBtn')}</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {citizenUser && !submissionSuccess && (
          <div className="mb-6 space-y-3">
            {draftRestored && (
              <div className="px-4 py-2.5 rounded-xl bg-blue-50 border border-blue-200 text-xs font-semibold text-blue-800 flex items-center justify-between">
                <span>{t('citDraftRestoredNotice')}</span>
                <button
                  type="button"
                  onClick={() => setDraftRestored(false)}
                  className="text-blue-600 hover:text-blue-900"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
            <MyComplaintsList compact={true} refreshTrigger={myComplaintsRefresh} />
          </div>
        )}

        {/* Confirmation State */}
        {submissionSuccess ? (
          <div className="bg-white rounded-2xl p-8 border border-emerald-200 shadow-xl text-center space-y-6">
            <div className="w-16 h-16 bg-emerald-100 text-emerald-600 rounded-full flex items-center justify-center mx-auto">
              <CheckCircle2 className="w-10 h-10" />
            </div>

            <div>
              <span className="text-xs font-bold text-emerald-700 bg-emerald-50 px-3 py-1 rounded-full uppercase tracking-wider">
                {t('regSuccessBadge')}
              </span>
              <h2 className="text-2xl font-extrabold text-slate-900 mt-3">
                {t('regTrackingId')} <span className="text-gov-primary font-mono">{submissionSuccess.tracking_id}</span>
              </h2>
              <p className="text-sm text-slate-600 max-w-lg mx-auto mt-2">
                {t('regSuccessNote')}
              </p>
            </div>

            {/* Summary Box */}
            <div className="bg-slate-50 rounded-xl p-5 border border-slate-200 text-left text-xs space-y-2 max-w-lg mx-auto">
              <div className="flex justify-between border-b pb-1.5">
                <span className="text-slate-500">{t('regFullName')}:</span>
                <span className="font-semibold text-slate-800">{submissionSuccess.citizen_name}</span>
              </div>
              <div className="flex justify-between border-b pb-1.5">
                <span className="text-slate-500">{t('regPhone')}:</span>
                <span className="font-semibold text-slate-800">{submissionSuccess.citizen_phone}</span>
              </div>
              <div className="flex justify-between border-b pb-1.5">
                <span className="text-slate-500">{t('regCategory')}:</span>
                <span className="font-semibold text-slate-800">{translateCategory(submissionSuccess.category)}</span>
              </div>
              <div className="flex justify-between border-b pb-1.5">
                <span className="text-slate-500">{t('regAiPriority')}</span>
                <span className="font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded">
                  {translatePriority(submissionSuccess.priority)}
                </span>
              </div>
              <div className="flex justify-between border-b pb-1.5">
                <span className="text-slate-500">{t('regDistrict')} / {t('regTaluk')}:</span>
                <span className="font-semibold text-slate-800">
                  {submissionSuccess.district || selectedDistrict} / {submissionSuccess.taluk || selectedTaluk}
                </span>
              </div>
              <div className="flex justify-between border-b pb-1.5">
                <span className="text-slate-500">{t('regVillageGP')}:</span>
                <span className="font-semibold text-slate-800">
                  {submissionSuccess.village_name} {submissionSuccess.pincode ? `(${submissionSuccess.pincode})` : ''}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">{t('regAddressLabel')}:</span>
                <span className="font-semibold text-slate-800">{submissionSuccess.address}</span>
              </div>

              {submissionSuccess.image_url && (
                <div className="pt-2 border-t flex items-center justify-between">
                  <span className="text-slate-500">{t('regPhotoLabel')}:</span>
                  <a
                    href={submissionSuccess.image_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-gov-primary hover:underline font-bold inline-flex items-center gap-1"
                  >
                    <span>{t('imgViewFull')}</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
              )}
            </div>

            {/* Action Buttons */}
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4 pt-4">
              <Link
                href={`/track?id=${submissionSuccess.tracking_id}`}
                className="w-full sm:w-auto bg-gov-primary hover:bg-blue-900 text-white font-bold px-6 py-3 rounded-xl shadow transition flex items-center justify-center gap-2 text-sm"
              >
                <span>{t('regTrackBtn')}</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
              <button
                onClick={() => {
                  setSubmissionSuccess(null);
                  setVoiceMeta(null);
                  setFormData({
                    citizen_name: citizenUser?.full_name || '',
                    citizen_phone: citizenUser?.phone || '',
                    category: 'Streetlight issues',
                    description: '',
                    image_url: '',
                  });
                }}
                className="w-full sm:w-auto bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold px-6 py-3 rounded-xl transition text-sm"
              >
                {t('regAnotherBtn')}
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} noValidate className="bg-white rounded-2xl p-6 sm:p-10 border border-slate-200 shadow-sm space-y-8">
            {errorMsg && (
              <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-start gap-3">
                <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
                <div>
                  <p className="font-bold">{t('errSubmissionTitle')}</p>
                  <p className="text-xs mt-0.5">{errorMsg}</p>
                </div>
              </div>
            )}

            {/* Section 1: Citizen Details */}
            <div className="space-y-4">
              <div className="border-b border-slate-100 pb-2 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <User className="w-4 h-4 text-gov-primary" />
                  <span>{t('regSection1')}</span>
                </h3>
                {citizenUser && (
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200 px-2.5 py-0.5 rounded-full">
                    <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
                    <span>{t('citVerifiedAccountBadge')} ({citizenUser.email})</span>
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="field-citizen-name" className="block text-xs font-semibold text-slate-700 mb-1.5">
                    {t('regFullName')} <span className="text-red-500">*</span>
                  </label>
                  <input
                    id="field-citizen-name"
                    type="text"
                    required
                    readOnly={Boolean(citizenUser)}
                    maxLength={100}
                    autoComplete="name"
                    placeholder={t('regFullNamePlaceholder')}
                    value={formData.citizen_name}
                    onChange={(e) => {
                      if (!citizenUser) handleNameChange(e.target.value);
                    }}
                    onBlur={() => {
                      if (!citizenUser) {
                        const err = validateNameValue(formData.citizen_name);
                        if (err) {
                          setFieldErrors((prev) => ({ ...prev, citizen_name: err }));
                        }
                      }
                    }}
                    aria-invalid={Boolean(fieldErrors.citizen_name)}
                    className={`w-full px-4 py-2.5 rounded-xl border text-sm outline-none transition ${
                      citizenUser
                        ? 'border-emerald-200 bg-emerald-50/40 text-slate-700 cursor-not-allowed'
                        : fieldErrors.citizen_name
                        ? 'border-red-500 bg-red-50/40 focus:ring-2 focus:ring-red-200 focus:border-red-500'
                        : 'border-slate-300 focus:ring-2 focus:ring-gov-primary focus:border-gov-primary'
                    }`}
                  />
                  {fieldErrors.citizen_name ? (
                    <p role="alert" className="text-xs text-red-600 font-medium mt-1.5 flex items-center gap-1.5">
                      <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                      <span>{fieldErrors.citizen_name}</span>
                    </p>
                  ) : (
                    <p className="text-[11px] text-slate-500 mt-1">
                      {citizenUser ? t('citLockedNote') : t('regFullNameHint')}
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="field-citizen-phone" className="block text-xs font-semibold text-slate-700 mb-1.5">
                    {t('regPhone')} <span className="text-red-500">*</span>
                  </label>
                  <div className="relative">
                    <span className="absolute left-3.5 top-3 text-xs font-semibold text-slate-500">+91</span>
                    <input
                      id="field-citizen-phone"
                      type="tel"
                      inputMode="numeric"
                      pattern="[0-9]{10}"
                      maxLength={10}
                      required
                      readOnly={Boolean(citizenUser)}
                      autoComplete="tel-national"
                      placeholder={t('regPhonePlaceholder')}
                      value={formData.citizen_phone.replace(/^\+91/, '')}
                      onChange={(e) => {
                        if (!citizenUser) handlePhoneChange(e.target.value);
                      }}
                      onBlur={() => {
                        if (!citizenUser) {
                          const digits = formData.citizen_phone.replace(/^\+91/, '').replace(/\D/g, '');
                          const err = validatePhoneDigits(digits);
                          if (err) {
                            setFieldErrors((prev) => ({ ...prev, citizen_phone: err }));
                          }
                        }
                      }}
                      aria-invalid={Boolean(fieldErrors.citizen_phone)}
                      className={`w-full pl-12 pr-14 py-2.5 rounded-xl border text-sm outline-none transition ${
                        citizenUser
                          ? 'border-emerald-200 bg-emerald-50/40 text-slate-700 cursor-not-allowed'
                          : fieldErrors.citizen_phone
                          ? 'border-red-500 bg-red-50/40 focus:ring-2 focus:ring-red-200 focus:border-red-500'
                          : 'border-slate-300 focus:ring-2 focus:ring-gov-primary focus:border-gov-primary'
                      }`}
                    />
                    <span className={`absolute right-3.5 top-3 text-[11px] font-semibold ${
                      formData.citizen_phone.replace(/^\+91/, '').length === 10 ? 'text-emerald-600' : 'text-slate-400'
                    }`}>
                      {formData.citizen_phone.replace(/^\+91/, '').length}/10
                    </span>
                  </div>
                  {fieldErrors.citizen_phone ? (
                    <p role="alert" className="text-xs text-red-600 font-medium mt-1.5 flex items-center gap-1.5">
                      <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                      <span>{fieldErrors.citizen_phone}</span>
                    </p>
                  ) : (
                    <p className="text-[11px] text-slate-500 mt-1">{t('regPhoneHint')}</p>
                  )}
                </div>
              </div>
            </div>

            {/* Section 2: Grievance Details */}
            <div className="space-y-4">
              <div className="border-b border-slate-100 pb-2">
                <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <FileText className="w-4 h-4 text-gov-primary" />
                  <span>{t('regSection2')}</span>
                </h3>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  {t('regCategory')} <span className="text-red-500">*</span>
                </label>
                <select
                  value={formData.category}
                  onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                  className="w-full px-4 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-gov-primary focus:border-gov-primary outline-none bg-white"
                >
                  {CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>
                      {translateCategory(cat)}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <label htmlFor="field-description" className="block text-xs font-semibold text-slate-700">
                    {t('regDescription')} <span className="text-red-500">*</span>
                  </label>
                  <div className="flex flex-wrap items-center gap-3">
                    <VoiceInputButton
                      onTranscribed={(payload) => {
                        const displayTxt =
                          payload.detectedLanguage === 'kn' && lang === 'EN' && payload.englishTranslation
                            ? payload.englishTranslation
                            : payload.originalTranscript;
                        setVoiceMeta({
                          originalTranscript: payload.originalTranscript,
                          englishTranslation: payload.englishTranslation,
                          detectedLanguage: payload.detectedLanguage,
                        });
                        setFormData((prev) => ({
                          ...prev,
                          description: prev.description.trim()
                            ? `${prev.description.trim()} ${displayTxt}`
                            : displayTxt,
                          category:
                            payload.suggestedCategory && CATEGORIES.includes(payload.suggestedCategory)
                              ? payload.suggestedCategory
                              : prev.category,
                        }));
                        clearFieldError('description');
                      }}
                      onError={(msg) => setErrorMsg(msg)}
                    />
                    <button
                      type="button"
                      onClick={handleRunAiAnalysis}
                      disabled={isClassifying}
                      className="text-xs text-gov-primary hover:text-blue-800 font-semibold flex items-center gap-1 transition"
                    >
                      <Sparkles className="w-3.5 h-3.5 text-amber-500" />
                      <span>{isClassifying ? t('regAnalyzing') : t('regPreviewAI')}</span>
                    </button>
                  </div>
                </div>
                <textarea
                  id="field-description"
                  required
                  rows={4}
                  minLength={10}
                  placeholder={t('regDescPlaceholder')}
                  value={formData.description}
                  onChange={(e) => {
                    const val = e.target.value;
                    setFormData({ ...formData, description: val });
                    if (val.trim().length >= 10) clearFieldError('description');
                  }}
                  aria-invalid={Boolean(fieldErrors.description)}
                  className={`w-full px-4 py-3 rounded-xl border text-sm outline-none transition ${
                    fieldErrors.description
                      ? 'border-red-500 bg-red-50/40 focus:ring-2 focus:ring-red-200 focus:border-red-500'
                      : 'border-slate-300 focus:ring-2 focus:ring-gov-primary focus:border-gov-primary'
                  }`}
                />
                {voiceMeta && (
                  <div className="mt-2 p-3 rounded-xl bg-emerald-50/70 border border-emerald-200 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-emerald-800">
                        {t('regOriginalPreserved')} ({voiceMeta.detectedLanguage.toUpperCase()})
                      </span>
                      <span className="text-[11px] text-emerald-700">{t('regReviewHint')}</span>
                    </div>
                    <p className="text-slate-800 font-medium">{voiceMeta.originalTranscript}</p>
                    {voiceMeta.englishTranslation && voiceMeta.englishTranslation !== voiceMeta.originalTranscript && (
                      <p className="text-slate-600 text-[11px] pt-1 border-t border-emerald-200/70">
                        <b>{t('regProcessedEnglish')}</b> {voiceMeta.englishTranslation}
                      </p>
                    )}
                  </div>
                )}
                {fieldErrors.description && (
                  <p role="alert" className="text-xs text-red-600 font-medium mt-1.5 flex items-center gap-1.5">
                    <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                    <span>{fieldErrors.description}</span>
                  </p>
                )}
              </div>

              {/* AI Classification Preview Card */}
              {aiPreview && (
                <div className="p-4 rounded-xl bg-gradient-to-r from-blue-50 to-indigo-50 border border-blue-200 text-xs space-y-2">
                  <div className="flex items-center gap-1.5 text-gov-primary font-bold">
                    <Sparkles className="w-4 h-4 text-amber-500" />
                    <span>{t('regAiInsights')}</span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 text-slate-700">
                    <div>
                      <span className="text-slate-500 block">{t('regAiCategory')}</span>
                      <span className="font-semibold">{translateCategory(aiPreview.category)}</span>
                    </div>
                    <div>
                      <span className="text-slate-500 block">{t('regAiPriority')}</span>
                      <span className="font-bold text-amber-700">{translatePriority(aiPreview.priority)}</span>
                    </div>
                    <div>
                      <span className="text-slate-500 block">{t('regAiDepartment')}</span>
                      <span className="font-semibold">{translateDepartment(aiPreview.department)}</span>
                    </div>
                    <div>
                      <span className="text-slate-500 block">{t('regAiConfidence')}</span>
                      <span className="font-semibold">{(aiPreview.confidence * 100).toFixed(0)}%</span>
                    </div>
                  </div>
                  <p className="text-slate-600 italic pt-1 border-t border-blue-200/50">
                    {t('regAiSummary')} &quot;{aiPreview.summary}&quot;
                  </p>
                </div>
              )}
            </div>

            {/* Section 3: Karnataka Praja Seve iPGRS Location Section */}
            <div className="space-y-4 pt-2">
              <div className="border-b border-slate-100 pb-2">
                <div className="flex items-center gap-2">
                  <span className="w-6 h-6 rounded-full bg-gov-primary text-white text-xs font-bold flex items-center justify-center">
                    03
                  </span>
                  <h3 className="text-base font-bold text-slate-900">
                    {t('regSection3Title')}
                  </h3>
                </div>
                <p className="text-xs text-slate-500 mt-1 pl-8">
                  {t('regSection3Sub')}
                </p>
              </div>

              {/* 2-Column Responsive Layout */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
                {/* LEFT COLUMN: Map & Pin (5 Cols) */}
                <div className="lg:col-span-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-bold text-slate-500 tracking-wider uppercase">
                      {t('regPinOnMap')}
                    </span>
                  </div>

                  {/* Full-width Government Green Geolocation Button */}
                  <button
                    type="button"
                    onClick={handleUseCurrentLocation}
                    disabled={isLocating}
                    className="w-full bg-[#0D6E4E] hover:bg-[#09523a] text-white font-bold py-3 px-4 rounded-xl shadow transition flex items-center justify-center gap-2 text-sm disabled:opacity-75"
                  >
                    {isLocating ? (
                      <>
                        <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                        <span>{t('regDetectingLoc')}</span>
                      </>
                    ) : (
                      <>
                        <Crosshair className="w-4 h-4" />
                        <span>{t('regUseCurrentLoc')}</span>
                      </>
                    )}
                  </button>

                  {/* Search Bar with clickable Search button */}
                  <div className="flex gap-2">
                    <div className="relative flex-1">
                      <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3 pointer-events-none" />
                      <input
                        type="text"
                        placeholder={t('regSearchPlaceholder')}
                        value={searchLocationQuery}
                        onChange={(e) => setSearchLocationQuery(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            handleSearchLocation();
                          }
                        }}
                        className="w-full pl-10 pr-9 py-2.5 rounded-xl border border-slate-300 text-xs focus:ring-2 focus:ring-gov-primary focus:border-gov-primary outline-none"
                      />
                      {searchLocationQuery && (
                        <button
                          type="button"
                          onClick={() => setSearchLocationQuery('')}
                          className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-600"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => handleSearchLocation()}
                      disabled={isSearchingLocation || !searchLocationQuery.trim()}
                      className="px-3.5 py-2.5 rounded-xl bg-gov-primary hover:bg-blue-900 text-white text-xs font-bold transition disabled:opacity-50 shrink-0"
                    >
                      {isSearchingLocation ? '...' : t('regSearchBtn')}
                    </button>
                  </div>

                  {/* Helper Text */}
                  <p className="text-[11px] text-slate-500">
                    {t('regMapHelper')}
                  </p>

                  {/* Leaflet Map */}
                  <div className="relative">
                    <ComplaintMap
                      interactiveSelect={true}
                      selectedLocation={locationSelected}
                      onSelectLocation={handleMapLocationSelect}
                      height="290px"
                    />
                    <div className="absolute bottom-2 left-2 z-[400] bg-white/90 backdrop-blur-sm px-2.5 py-1 rounded text-[10px] font-mono font-semibold text-slate-700 shadow border border-slate-200">
                      {locationSelected.lat.toFixed(5)}, {locationSelected.lng.toFixed(5)}
                    </div>
                  </div>
                </div>

                {/* RIGHT COLUMN: Hierarchical Dropdowns & Form (7 Cols) */}
                <div className="lg:col-span-7 space-y-4">
                  {isReverseGeocoding && (
                    <div className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-blue-50 border border-blue-200 text-xs font-semibold text-blue-800">
                      <div className="w-3.5 h-3.5 border-2 border-gov-primary border-t-transparent rounded-full animate-spin shrink-0" />
                      <span>{t('regPinUpdating')}</span>
                    </div>
                  )}

                  {!isReverseGeocoding && pinAutoFilled && (
                    <div className="flex items-start gap-2 px-3.5 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-800">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                      <span>{t('regPinAutoFilled')}</span>
                    </div>
                  )}

                  {/* District & Taluk */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-bold text-slate-700 mb-1">
                        {t('regDistrict')} <span className="text-red-500">*</span>
                      </label>
                      <select
                        value={selectedDistrict}
                        onChange={(e) => handleDistrictChange(e.target.value)}
                        className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-xs font-semibold text-slate-800 bg-white focus:ring-2 focus:ring-gov-primary outline-none"
                      >
                        {KARNATAKA_DISTRICTS.map((dist) => (
                          <option key={dist.id} value={dist.id}>
                            {dist.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-bold text-slate-700 mb-1">
                        {t('regTaluk')} <span className="text-red-500">*</span>
                      </label>
                      <select
                        value={selectedTaluk}
                        onChange={(e) => setSelectedTaluk(e.target.value)}
                        className="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-xs font-semibold text-slate-800 bg-white focus:ring-2 focus:ring-gov-primary outline-none"
                      >
                        {currentTaluks.map((tk) => (
                          <option key={tk} value={tk}>
                            {tk}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {/* Village / Gram Panchayath & Ward & Pincode */}
                  <div className="grid grid-cols-1 sm:grid-cols-12 gap-3">
                    <div className="sm:col-span-7">
                      <label htmlFor="field-village-gp" className="block text-xs font-bold text-slate-700 mb-1">
                        {t('regVillageGP')} <span className="text-red-500">*</span>
                      </label>
                      <input
                        id="field-village-gp"
                        type="text"
                        required
                        placeholder="e.g. ಕಳತ್ತೂರು-ಕುತ್ಯಾರು / 108 Kalthur-KUTHYARU"
                        value={villageGP}
                        onChange={(e) => {
                          setVillageGP(e.target.value);
                          if (e.target.value.trim().length >= 2) clearFieldError('villageGP');
                        }}
                        aria-invalid={Boolean(fieldErrors.villageGP)}
                        className={`w-full px-3 py-2.5 rounded-xl border text-xs font-semibold text-slate-800 outline-none transition ${
                          fieldErrors.villageGP
                            ? 'border-red-500 bg-red-50/40 focus:ring-2 focus:ring-red-200'
                            : 'border-slate-300 focus:ring-2 focus:ring-gov-primary'
                        }`}
                      />
                      {fieldErrors.villageGP && (
                        <p role="alert" className="text-[11px] text-red-600 font-medium mt-1 flex items-center gap-1">
                          <AlertCircle className="w-3 h-3 shrink-0" />
                          <span>{fieldErrors.villageGP}</span>
                        </p>
                      )}
                    </div>

                    <div className="sm:col-span-2">
                      <label htmlFor="field-ward-number" className="block text-xs font-bold text-slate-700 mb-1">
                        {t('regWard')} <span className="text-red-500">*</span>
                      </label>
                      <input
                        id="field-ward-number"
                        type="text"
                        required
                        placeholder="Ward 1"
                        value={wardNumber}
                        onChange={(e) => {
                          setWardNumber(e.target.value);
                          if (e.target.value.trim()) clearFieldError('wardNumber');
                        }}
                        aria-invalid={Boolean(fieldErrors.wardNumber)}
                        className={`w-full px-3 py-2.5 rounded-xl border text-xs font-semibold text-slate-800 outline-none transition ${
                          fieldErrors.wardNumber
                            ? 'border-red-500 bg-red-50/40 focus:ring-2 focus:ring-red-200'
                            : 'border-slate-300 focus:ring-2 focus:ring-gov-primary'
                        }`}
                      />
                      {fieldErrors.wardNumber && (
                        <p role="alert" className="text-[11px] text-red-600 font-medium mt-1 flex items-center gap-1">
                          <AlertCircle className="w-3 h-3 shrink-0" />
                          <span>{fieldErrors.wardNumber}</span>
                        </p>
                      )}
                    </div>

                    <div className="sm:col-span-3">
                      <label htmlFor="field-pincode" className="block text-xs font-bold text-slate-700 mb-1">
                        {t('regPincode')}
                      </label>
                      <input
                        id="field-pincode"
                        type="text"
                        inputMode="numeric"
                        maxLength={6}
                        placeholder="574106"
                        value={pincode}
                        onChange={(e) => {
                          const digits = e.target.value.replace(/\D/g, '').slice(0, 6);
                          setPincode(digits);
                          if (!digits || digits.length === 6) clearFieldError('pincode');
                        }}
                        aria-invalid={Boolean(fieldErrors.pincode)}
                        className={`w-full px-3 py-2.5 rounded-xl border text-xs font-semibold text-slate-800 outline-none transition ${
                          fieldErrors.pincode
                            ? 'border-red-500 bg-red-50/40 focus:ring-2 focus:ring-red-200'
                            : 'border-slate-300 focus:ring-2 focus:ring-gov-primary'
                        }`}
                      />
                      {fieldErrors.pincode && (
                        <p role="alert" className="text-[11px] text-red-600 font-medium mt-1 flex items-center gap-1">
                          <AlertCircle className="w-3 h-3 shrink-0" />
                          <span>{fieldErrors.pincode}</span>
                        </p>
                      )}
                    </div>
                  </div>

                  {/* Address / Landmark with Speech-to-Text and Clear */}
                  <div>
                    <label htmlFor="field-specific-address" className="block text-xs font-bold text-slate-700 mb-1">
                      {t('regAddressLabel')} <span className="text-red-500">*</span>
                    </label>
                    <div className="relative">
                      <textarea
                        id="field-specific-address"
                        required
                        rows={3}
                        placeholder={t('regAddressPlaceholder')}
                        value={specificAddress}
                        onChange={(e) => {
                          setSpecificAddress(e.target.value);
                          if (e.target.value.trim().length >= 3) clearFieldError('specificAddress');
                        }}
                        aria-invalid={Boolean(fieldErrors.specificAddress)}
                        className={`w-full px-3.5 py-2.5 pr-20 rounded-xl border text-xs text-slate-800 outline-none transition ${
                          fieldErrors.specificAddress
                            ? 'border-red-500 bg-red-50/40 focus:ring-2 focus:ring-red-200'
                            : 'border-slate-300 focus:ring-2 focus:ring-gov-primary'
                        }`}
                      />
                      <div className="absolute right-2.5 bottom-3 flex items-center gap-1.5">
                        {specificAddress && (
                          <button
                            type="button"
                            onClick={() => setSpecificAddress('')}
                            title={t('regClearAddr')}
                            className="p-1 rounded-full text-slate-400 hover:text-slate-600 hover:bg-slate-100"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={handleToggleVoiceInput}
                          title={t('regVoiceAddr')}
                          className={`p-1.5 rounded-full transition ${
                            isListeningVoice
                              ? 'bg-red-500 text-white animate-pulse'
                              : 'text-slate-500 hover:text-gov-primary hover:bg-slate-100'
                          }`}
                        >
                          {isListeningVoice ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
                        </button>
                      </div>
                    </div>
                    {fieldErrors.specificAddress && (
                      <p role="alert" className="text-xs text-red-600 font-medium mt-1.5 flex items-center gap-1.5">
                        <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                        <span>{fieldErrors.specificAddress}</span>
                      </p>
                    )}
                  </div>

                  {/* DETECTED FROM THE PIN Card */}
                  <div className="bg-slate-50 rounded-xl p-4 border border-slate-200 text-xs space-y-2">
                    <span className="text-[10px] font-bold tracking-wider uppercase text-slate-400 block">
                      {t('regDetectedFromPin')}
                    </span>
                    <div className="grid grid-cols-2 gap-2 text-slate-700">
                      <div>
                        <span className="text-slate-400 block text-[10px]">{t('regDistrict')}</span>
                        <span className="font-semibold text-slate-800">{pinDetected.district}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[10px]">{t('regTaluk')}</span>
                        <span className="font-semibold text-slate-800">{pinDetected.taluk}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[10px]">{t('regVillageGP')}</span>
                        <span className="font-semibold text-slate-800">{pinDetected.village}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[10px]">{t('regPincode')}</span>
                        <span className="font-semibold text-slate-800">{pinDetected.pincode}</span>
                      </div>
                    </div>

                    <div className="pt-2 border-t border-slate-200/60 text-[11px] text-amber-800 flex items-start gap-1.5 font-medium">
                      <span className="shrink-0 text-sm">⚠️</span>
                      <span>{t('regMapDisclaimer')}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Section 4: Photo Evidence Upload (Cloudinary + Local Storage Fallback) */}
            <div className="space-y-4 pt-2">
              <div className="border-b border-slate-100 pb-2">
                <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <Upload className="w-4 h-4 text-gov-primary" />
                  <span>{t('regSection4Title')}</span>
                </h3>
                <p className="text-xs text-slate-500 mt-1">
                  {t('regSection4Sub')}
                </p>
              </div>

              <ImageUpload
                value={formData.image_url}
                onChange={(url) => setFormData((prev) => ({ ...prev, image_url: url || '' }))}
                folder="gramseva_complaints"
                label={t('regPhotoLabel')}
                helperText={t('regPhotoHelper')}
              />
            </div>

            {/* Submit Button */}
            <div className="pt-4 border-t border-slate-200 flex items-center justify-end gap-4">
              <Link
                href="/"
                className="px-6 py-3 rounded-xl border border-slate-300 text-slate-700 font-semibold text-sm hover:bg-slate-100 transition"
              >
                {t('regCancel')}
              </Link>
              <button
                type="submit"
                disabled={isSubmitting || isCheckingDuplicate}
                className="bg-gov-primary hover:bg-blue-900 text-white font-bold px-8 py-3.5 rounded-xl shadow-lg transition flex items-center gap-2 text-sm disabled:opacity-70"
              >
                {isCheckingDuplicate ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>{t('dupCheckingStatus')}</span>
                  </>
                ) : isSubmitting ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>{t('regSubmitting')}</span>
                  </>
                ) : (
                  <>
                    <span>{t('regSubmit')}</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </div>
          </form>
        )}

        {duplicateMatches && duplicateMatches.length > 0 && (
          <DuplicateWarningModal
            matches={duplicateMatches}
            isSubmitting={isSubmitting}
            onConfirmDifferentIssue={() => executeFinalSubmit(true)}
            onDismissToEdit={() => setDuplicateMatches(null)}
          />
        )}
      </div>
    </div>
  );
}

export default function RegisterComplaintPage() {
  return (
    <Suspense fallback={
      <div className="py-24 text-center">
        <div className="w-8 h-8 border-4 border-gov-primary border-t-transparent rounded-full animate-spin mx-auto mb-2" />
        <p className="text-xs text-slate-500 font-semibold">Loading Grievance Portal...</p>
      </div>
    }>
      <RegisterForm />
    </Suspense>
  );
}
