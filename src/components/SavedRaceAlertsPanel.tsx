import { useEffect, useState } from 'react';
import { RefreshCcw, Trash2 } from 'lucide-react';
import {
  ALERT_EVENT, checkSavedRaceChanges, clearSavedRaceAlerts,
  readLastSavedCheck, readSavedRaceAlerts,
  type SavedRaceAlert,
} from '@/lib/saved-race-alerts';
import { devicePushStatus, enableDevicePush, disableDevicePush } from '@/lib/push-client';
import { useLang } from '@/lib/i18n';
import { savedChangeText, useT } from '@/lib/translate';
import { displayRaceName } from '@/lib/race-name';

export function SavedRaceAlertsPanel({ savedCount }: { savedCount: number }) {
  const t = useT();
  const { lang, locale } = useLang();
  const [alerts, setAlerts] = useState<SavedRaceAlert[]>([]);
  const [lastCheck, setLastCheck] = useState('');
  const [pushSubscribed, setPushSubscribed] = useState(false);
  const [pushAvailable, setPushAvailable] = useState(true);
  const [permission, setPermission] = useState('default');
  const [working, setWorking] = useState(false);
  const [enabling, setEnabling] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    const refresh = () => {
      setAlerts(readSavedRaceAlerts());
      setLastCheck(readLastSavedCheck());
    };
    refresh();
    void devicePushStatus().then(status => {
      setPushAvailable(status.supported);
      setPushSubscribed(status.subscribed);
      setPermission(status.permission);
    }).catch(() => setPushAvailable(false));
    window.addEventListener(ALERT_EVENT, refresh);
    window.addEventListener('storage', refresh);
    return () => {
      window.removeEventListener(ALERT_EVENT, refresh);
      window.removeEventListener('storage', refresh);
    };
  }, []);

  const checkNow = async () => {
    setWorking(true); setMessage('');
    try {
      if (!navigator.onLine) {
        setMessage(t('You appear to be offline. Changes will be checked when you reconnect.'));
        return;
      }
      const found = await checkSavedRaceChanges(true);
      setMessage(found.length ? t('{n} saved race(s) changed.', { n: found.length }) : t('No new verified changes were found in your saved races.'));
    } catch {
      setMessage(t('Could not check updates. Try again when you have a connection.'));
    } finally { setWorking(false); }
  };


  return <section aria-label={t('Saved race updates')} className="yp-panel space-y-4">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="yp-heading">{t('Notifications for saved races')}</h2>
        <p className="mt-3 max-w-2xl">
          {t('Changes to your saved races are compared on this device whenever you open Young Peloton. No account is needed.')}
        </p>
      </div>
      <button type="button" disabled={working || savedCount===0} onClick={() => void checkNow()}
        className="yp-button">
        <RefreshCcw size={15}/> {working ? t('Checking…') : t('Check for changes')}
      </button>
    </div>
    <p className="max-w-[84ch] text-[.9375rem] text-ink-soft">
      {t('General changes to saved race data are checked whenever Young Peloton is open. To be notified while the app is closed, enable push alerts above.')}{' '}
      {t('Last comparison: {when}.', { when: lastCheck ? new Date(lastCheck).toLocaleString(locale) : t('not checked yet') })}
    </p>
    {message && <p role="status" className="font-semibold">{message}</p>}
    {alerts.length > 0 ? <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="yp-subheading">{t('Recent changes ({n})', { n: alerts.length })}</h3>
        <button type="button" className="inline-flex min-h-11 items-center gap-1.5 yp-link"
          onClick={() => clearSavedRaceAlerts()}><Trash2 size={16} aria-hidden="true"/> {t('Clear history')}</button>
      </div>
      <div className="max-h-[420px] overflow-y-auto">
        {alerts.map(item => <article className="border-t border-line py-3" key={item.id}>
          <h4 className="font-semibold">{displayRaceName(item.raceName)}</h4>
          <p className="mt-1 text-[.9375rem] text-ink-soft">{new Date(item.checkedAt).toLocaleString(locale)}</p>
          <ul className="mt-2 list-disc space-y-1 pl-5">{item.changes.map((change,i) => <li key={i}>{savedChangeText(change, lang)}</li>)}</ul>
        </article>)}
      </div>
    </> : <p className="text-ink-soft">{t('No changes to your saved races recorded on this device yet.')}</p>}
  </section>;
}
