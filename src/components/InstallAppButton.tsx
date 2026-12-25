import { useEffect, useState } from 'react';
import { Download, X } from 'lucide-react';
import {
  browserLabels,
  detectInstallEnvironment,
  getInstallGuidance,
  platformLabels,
  type InstallBrowser,
  type InstallEnvironment,
  type InstallPlatform,
} from '@/lib/pwa-install';
import { useT } from '@/lib/translate';

type InstallPrompt = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
};

const initialEnvironment: InstallEnvironment = { browser: 'other', platform: 'other' };

export function InstallAppButton() {
  const t = useT();
  const [promptEvent, setPromptEvent] = useState<InstallPrompt | null>(null);
  const [instructions, setInstructions] = useState(false);
  const [installed, setInstalled] = useState(false);
  const [environment, setEnvironment] = useState<InstallEnvironment>(initialEnvironment);
  const [message, setMessage] = useState('');
  const [prompting, setPrompting] = useState(false);

  useEffect(() => {
    const standalone = window.matchMedia('(display-mode: standalone)').matches ||
      Boolean((navigator as Navigator & { standalone?: boolean }).standalone);
    setInstalled(standalone);
    setEnvironment(detectInstallEnvironment(
      navigator.userAgent,
      navigator.platform,
      navigator.maxTouchPoints,
    ));
    const onBeforeInstall = (event: Event) => {
      event.preventDefault();
      setPromptEvent(event as InstallPrompt);
    };
    const onInstalled = () => {
      setInstalled(true);
      setInstructions(false);
      setPromptEvent(null);
    };
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    window.addEventListener('appinstalled', onInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', onBeforeInstall);
      window.removeEventListener('appinstalled', onInstalled);
    };
  }, []);

  useEffect(() => {
    if (!instructions) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setInstructions(false);
    };
    document.addEventListener('keydown', escape);
    return () => document.removeEventListener('keydown', escape);
  }, [instructions]);

  if (installed) return null;

  const showInstall = async () => {
    setMessage('');
    if (!promptEvent) {
      setInstructions(true);
      return;
    }
    setPrompting(true);
    try {
      // Only browsers exposing beforeinstallprompt can be asked to install directly.
      await promptEvent.prompt();
      const result = await promptEvent.userChoice;
      setPromptEvent(null);
      if (result.outcome !== 'accepted') {
        setMessage(t('You can also install from your browser menu using these instructions.'));
        setInstructions(true);
      }
    } catch {
      setPromptEvent(null);
      setMessage(t('Your browser could not start installation automatically. Follow these steps instead.'));
      setInstructions(true);
    } finally {
      setPrompting(false);
    }
  };

  const guidance = getInstallGuidance(environment);
  return <>
    <button
      type="button"
      disabled={prompting}
      onClick={() => void showInstall()}
      className="yp-tool"
      aria-haspopup="dialog"
    >
      <Download size={18} aria-hidden="true"/><span className="max-sm:sr-only">{prompting ? t('Installing…') : t('Install app')}</span>
    </button>
    {instructions && <div
      role="presentation"
      onClick={() => setInstructions(false)}
      className="fixed inset-0 z-[100] flex items-center justify-center bg-ink/70 p-4"
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="yp-install-title"
        onClick={event => event.stopPropagation()}
        className="max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-[6px] bg-white p-5 text-left text-ink sm:p-7"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="yp-install-title" className="yp-heading">{t('Install Young Peloton')}</h2>
            <p className="mt-2">{t('Add Young Peloton to your Home Screen, Start menu or desktop.')} {t('No account needed')}.</p>
          </div>
          <button
            type="button"
            onClick={() => setInstructions(false)}
            aria-label={t('Close installation instructions')}
            className="yp-button !px-2.5"
          ><X size={18}/></button>
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          <label className="font-semibold">
            {t('Browser')}
            <select
              value={environment.browser}
              onChange={event => setEnvironment(previous => ({
                ...previous, browser: event.target.value as InstallBrowser,
              }))}
              className="yp-field mt-1 font-normal"
              aria-label={t('Choose your browser')}
            >
              {Object.entries(browserLabels).map(([value, name]) => <option key={value} value={value}>{t(name)}</option>)}
            </select>
          </label>
          <label className="font-semibold">
            {t('Device')}
            <select
              value={environment.platform}
              onChange={event => setEnvironment(previous => ({
                ...previous, platform: event.target.value as InstallPlatform,
              }))}
              className="yp-field mt-1 font-normal"
              aria-label={t('Choose your device')}
            >
              {Object.entries(platformLabels).map(([value, name]) => <option key={value} value={value}>{t(name)}</option>)}
            </select>
          </label>
        </div>
        <ol className="mt-5 list-decimal space-y-3 pl-5">
          {guidance.steps.map((step, index) => <li key={index}>{t(step)}</li>)}
        </ol>
        <p className="yp-note mt-5 text-[.9375rem]">{t(guidance.note)}</p>
        {message && <p role="status" className="mt-3 font-semibold">{message}</p>}
        <p className="mt-4 text-[.9375rem] text-ink-soft">
          {t('Installing is free. The website still works in every browser even when standalone installation is unavailable. Bookmarks are saved separately by different browsers and may also be separate inside an installed app. Transfer saved races using')}{' '}
          <strong>{t('Saved → Backup (.json) / Restore backup')}</strong>.
        </p>
        <button
          type="button"
          onClick={() => setInstructions(false)}
          className="yp-button yp-button-solid mt-5 w-full"
        >{t('Done')}</button>
      </section>
    </div>}
  </>;
}
