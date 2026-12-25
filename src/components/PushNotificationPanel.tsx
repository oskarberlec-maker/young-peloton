import { useEffect, useState } from 'react';
import { BellRing, BellOff, ShieldCheck } from 'lucide-react';
import { devicePushStatus, enableDevicePush, disableDevicePush, type PushStatus } from '@/lib/push-client';
import { useT } from '@/lib/translate';

const EMPTY: PushStatus = {supported:false,subscribed:false,permission:'unsupported'};

export function PushNotificationPanel({savedCount}:{savedCount:number}) {
  const t=useT();
  const [status,setStatus]=useState<PushStatus>(EMPTY);
  const [checking,setChecking]=useState(true);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');

  useEffect(()=>{
    let active=true;
    void devicePushStatus()
      .then(next=>{if(active)setStatus(next);})
      .catch(()=>undefined)
      .finally(()=>{if(active)setChecking(false);});
    return ()=>{active=false;};
  },[]);

  const toggle=async()=>{
    setBusy(true);
    setMessage('');
    try {
      if(status.subscribed){
        await disableDevicePush();
        setMessage(t('Push alerts have been turned off on this device.'));
      }else{
        await enableDevicePush();
        setMessage(t('Enabled! You will be alerted when a saved race gets a verified date for the next season, or when a saved race changes date or is cancelled.'));
      }
    }catch(error){
      setMessage(error instanceof Error?t(error.message):t('Notifications could not be enabled.'));
    }finally{
      setStatus(await devicePushStatus().catch(()=>EMPTY));
      setBusy(false);
    }
  };

  return <section aria-label={t('Push alerts for saved races')} className="yp-panel">
    <div className="flex flex-wrap items-start justify-between gap-5">
      <div className="max-w-2xl">
        <h2 className="yp-heading">{t('Push alerts for your saved races')}</h2>
        <p className="mt-3">
          {t('Save races, then enable alerts. This device is notified—even when the app is closed—when a saved race gets a verified date for the next season, or when a saved race changes date or is cancelled according to its official source.')}
        </p>
        <p className="mt-3 font-semibold">
          {checking?t('Checking notification support…'):status.subscribed?t('Push notifications enabled'):t('Push notifications off')}
          {savedCount===0?' · '+t('Save a race to follow it.'):''}
        </p>
      </div>
      <button type="button" disabled={busy||checking||!status.supported} onClick={()=>void toggle()}
        className="yp-button yp-button-solid shrink-0">
        {status.subscribed?<BellOff size={17}/>:<BellRing size={17}/>}
        {busy?t('Updating…'):status.subscribed?t('Turn off alerts'):t('Enable alerts')}
      </button>
    </div>
    {!checking&&!status.supported&&<p className="yp-note mt-4 max-w-[80ch]">
      {t("Push isn't supported in this browser or installation. On iPhone, open Young Peloton from the Home Screen (iOS 16.4 or later), then tap Enable. On computers and Android, use an up-to-date compatible browser. In-app change notices remain available.")}
    </p>}
    {message&&<p role="status" className="mt-3 font-semibold">{message}</p>}
    <p className="mt-4 flex max-w-[84ch] items-start gap-2 text-[.9375rem] text-ink-soft">
      <ShieldCheck size={18} aria-hidden="true" className="mt-0.5 shrink-0"/>
      {t("No account required. To deliver relevant alerts, the server stores your device's push subscription and protected fingerprints of the race IDs you've saved—not your name or email. You can disable notifications at any time. Browser and installed-app saved lists may be separate.")}
    </p>
  </section>;
}
