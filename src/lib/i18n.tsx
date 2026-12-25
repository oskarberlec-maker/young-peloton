import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { SITE_URL } from './site';

/** Interface languages. Race names, places and source notes stay in their published form. */
export const LANGS = [
  { code: 'en', label: 'English', short: 'EN', locale: 'en-GB' },
  { code: 'sl', label: 'Slovenščina', short: 'SL', locale: 'sl-SI' },
  { code: 'it', label: 'Italiano', short: 'IT', locale: 'it-IT' },
  { code: 'de', label: 'Deutsch', short: 'DE', locale: 'de-DE' },
  { code: 'fr', label: 'Français', short: 'FR', locale: 'fr-FR' },
] as const;
export type Lang = (typeof LANGS)[number]['code'];
export type Translations<T> = Record<Lang, T>;

const STORAGE_KEY = 'yp-lang';
export const isLang = (value: unknown): value is Lang => LANGS.some(l => l.code === value);
export const localeOf = (lang: Lang) => LANGS.find(l => l.code === lang)!.locale;

/** Reads ?lang= from a parsed search object or a raw query string. */
export function langFromSearch(search: unknown): Lang {
  const value = typeof search === 'string'
    ? new URLSearchParams(search).get('lang')
    : (search as Record<string, unknown> | undefined)?.['lang'];
  return isLang(value) ? value : 'en';
}

/** Canonical and alternate-language URLs for a path, for search engines. */
export function langLinks(path: string, lang: Lang) {
  const url = (l: Lang) => SITE_URL + path + (l === 'en' ? '' : `${path.includes('?') ? '&' : '?'}lang=${l}`);
  return [
    { rel: 'canonical', href: url(lang) },
    ...LANGS.map(l => ({ rel: 'alternate', hrefLang: l.code, href: url(l.code) })),
    { rel: 'alternate', hrefLang: 'x-default', href: url('en') },
  ];
}

/** Search params that keep the interface language on internal links (`{}` for English). */
export function langSearch(lang: Lang): { lang?: Lang } {
  return lang === 'en' ? {} : { lang };
}

/** Adds ?lang= to an internal href (kept off for English, the default). */
export function withLang(href: string, lang: Lang): string {
  if (lang === 'en') return href;
  const [path, hash = ''] = href.split('#');
  return `${path}${path!.includes('?') ? '&' : '?'}lang=${lang}${hash ? '#' + hash : ''}`;
}

/** Route search validation that only accepts a supported, non-default language. */
export function validateLangSearch(search: Record<string, unknown>): { lang?: Lang } {
  const value = search['lang'];
  return isLang(value) && value !== 'en' ? { lang: value } : {};
}

type LangState = { lang: Lang; locale: string; setLang: (lang: Lang) => void };
const LangContext = createContext<LangState>({ lang: 'en', locale: 'en-GB', setLang: () => {} });

export function LangProvider({ initial, children }: { initial: Lang; children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initial);

  // An explicit ?lang= wins and is remembered; otherwise follow a saved choice or the browser language.
  useEffect(() => {
    const fromUrl = new URLSearchParams(window.location.search).get('lang');
    if (isLang(fromUrl)) {
      setLangState(fromUrl);
      try { window.localStorage.setItem(STORAGE_KEY, fromUrl); } catch { /* storage disabled */ }
      return;
    }
    let preferred: string | null = null;
    try { preferred = window.localStorage.getItem(STORAGE_KEY); } catch { /* storage disabled */ }
    if (!preferred) preferred = (navigator.language || 'en').slice(0, 2).toLowerCase();
    if (isLang(preferred)) setLangState(preferred);
  }, [initial]);

  useEffect(() => { document.documentElement.lang = lang; }, [lang]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try { window.localStorage.setItem(STORAGE_KEY, next); } catch { /* storage disabled */ }
    const url = new URL(window.location.href);
    if (next === 'en') url.searchParams.delete('lang'); else url.searchParams.set('lang', next);
    window.history.replaceState(window.history.state, '', url.toString());
  }, []);

  return <LangContext.Provider value={{ lang, locale: localeOf(lang), setLang }}>{children}</LangContext.Provider>;
}

export const useLang = () => useContext(LangContext);

/** Picks the copy for the active language. */
export function useCopy<T>(copy: Translations<T>): T {
  return copy[useLang().lang];
}

const LANGUAGE_LABEL: Translations<string> = { en: 'Language', sl: 'Jezik', it: 'Lingua', de: 'Sprache', fr: 'Langue' };

export function LanguageSwitcher({ className = '' }: { className?: string }) {
  const { lang, setLang } = useLang();
  return (
    <label className={`yp-tool yp-language ${className}`}>
      <span className="sr-only">{LANGUAGE_LABEL[lang]}</span>
      <span aria-hidden="true">{LANGS.find(l => l.code === lang)!.short}</span>
      <svg viewBox="0 0 12 8" width="11" aria-hidden="true"><path d="M1 1.5l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
      <select
        value={lang}
        onChange={e => setLang(e.target.value as Lang)}
        aria-label={LANGUAGE_LABEL[lang]}
      >
        {LANGS.map(l => <option key={l.code} value={l.code}>{l.short} · {l.label}</option>)}
      </select>
    </label>
  );
}
