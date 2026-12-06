'use client';

import React, { createContext, useContext, useState, useEffect } from 'react';
import {
  Language,
  TRANSLATIONS,
  STATUS_LABELS,
  CATEGORY_LABELS,
  PRIORITY_LABELS,
  DEPARTMENT_LABELS,
} from './translations';

interface LanguageContextValue {
  lang: Language;
  setLang: (lang: Language) => void;
  toggleLanguage: () => void;
  t: (key: string) => string;
  translateStatus: (status: string) => string;
  translateCategory: (category: string) => string;
  translatePriority: (priority: string) => string;
  translateDepartment: (dept: string) => string;
}

const LanguageContext = createContext<LanguageContextValue | undefined>(undefined);

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Language>('EN');

  useEffect(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('gramseva_lang');
      if (saved === 'KN' || saved === 'EN') {
        setLangState(saved);
        document.documentElement.lang = saved === 'KN' ? 'kn' : 'en';
      }
    }
  }, []);

  const setLang = (next: Language) => {
    setLangState(next);
    if (typeof window !== 'undefined') {
      localStorage.setItem('gramseva_lang', next);
      document.documentElement.lang = next === 'KN' ? 'kn' : 'en';
    }
  };

  const toggleLanguage = () => {
    setLang(lang === 'EN' ? 'KN' : 'EN');
  };

  const t = (key: string): string => {
    return TRANSLATIONS[lang]?.[key] ?? TRANSLATIONS.EN[key] ?? key;
  };

  const translateStatus = (status: string): string => {
    return STATUS_LABELS[status]?.[lang] ?? status;
  };

  const translateCategory = (category: string): string => {
    return CATEGORY_LABELS[category]?.[lang] ?? category;
  };

  const translatePriority = (priority: string): string => {
    return PRIORITY_LABELS[priority]?.[lang] ?? priority;
  };

  const translateDepartment = (dept: string): string => {
    return DEPARTMENT_LABELS[dept]?.[lang] ?? dept;
  };

  return (
    <LanguageContext.Provider
      value={{
        lang,
        setLang,
        toggleLanguage,
        t,
        translateStatus,
        translateCategory,
        translatePriority,
        translateDepartment,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage(): LanguageContextValue {
  const ctx = useContext(LanguageContext);
  if (!ctx) {
    throw new Error('useLanguage must be used within a LanguageProvider');
  }
  return ctx;
}
