import { useEffect, useState } from 'react';
import { Bell, RefreshCcw, Trash2 } from 'lucide-react';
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


  return <section aria-label={t('Saved race updates')} className="space-y-4 rounded-xl border bg-white p-5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="flex items-center gap-2 text-xl font-bold"><Bell size={19}/> {t('Notifications for saved races')}</h2>
        <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
          {t('Changes to your saved races are compared on this device whenever you open Young Peloton. No account is needed.')}
        </p>
      </div>
      <button type="button" disabled={working || savedCount===0} onClick={() => void checkNow()}
        className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm font-semibold disabled:opacity-50">
        <RefreshCcw size={15}/> {working ? t('Checking…') : t('Check for changes')}
      </button>
    </div>
    <p className="text-xs text-muted-foreground">
      {t('General changes to saved race data are checked whenever Young Peloton is open. To be notified while the app is closed, enable push alerts above.')}{' '}
      {t('Last comparison: {when}.', { when: lastCheck ? new Date(lastCheck).toLocaleString(locale) : t('not checked yet') })}
    </p>
    {message && <p role="status" className="text-sm text-sky-800">{message}</p>}
    {alerts.length > 0 ? <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-bold">{t('Recent changes ({n})', { n: alerts.length })}</h3>
        <button type="button" className="inline-flex items-center gap-1 text-xs text-slate-600 underline"
          onClick={() => clearSavedRaceAlerts()}><Trash2 size={13}/> {t('Clear history')}</button>
      </div>
      <div className="max-h-[400px] space-y-3 overflow-y-auto">
        {alerts.map(item => <article className="rounded-md border border-sky-200 p-3" key={item.id}>
          <h4 className="font-semibold">{displayRaceName(item.raceName)}</h4>
          <p className="mt-1 text-xs text-muted-foreground">{new Date(item.checkedAt).toLocaleString(locale)}</p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{item.changes.map((change,i) => <li key={i}>{savedChangeText(change, lang)}</li>)}</ul>
        </article>)}
      </div>
    </> : <p className="text-sm text-muted-foreground">{t('No changes to your saved races recorded on this device yet.')}</p>}
  </section>;
}
