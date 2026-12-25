import { COUNTRY_REQUIREMENTS } from '@/lib/country-requirements';
import { countryLabel } from '@/lib/u19-data';
import { useLang } from '@/lib/i18n';
import { useT } from '@/lib/translate';

const clubLabel = {
  required:'Club required for regular Junior racing',
  usually:'Club normally used; exceptions not confirmed',
  optional:'Club not universally mandatory',
  conditional:'Depends on licence, age or race category',
  uncertain:'Club requirement is not yet established',
  unknown:'Club requirement is not yet established',
};
const soloLabel = {
  possible:'Individual / unattached pathway exists (check event rules)',
  conditional:'Individual entry depends on race and licence',
  'club-route':'Regular competition route is via club',
  unconfirmed:'Independent entry has not been verified',
};
const federationLabel = {
  'allowed-with-exceptions': 'Allowed with exceptions',
  conditional: 'Allowed subject to entry conditions',
  unconfirmed: 'Not confirmed by the federation',
};
export function CountryEntryGuide({codes}:{codes:string[]}) {
  const t = useT();
  const { lang } = useLang();
  if(!codes.length)return null;
  return <section aria-label={t('Junior racing entry requirements by selected country')} className="yp-panel mt-14">
    <h3 className="yp-heading">{codes.length===1?t('What do I need to race in the selected country?'):t('What do I need to race in the selected countries?')}</h3>
    <p className="mt-2 max-w-[80ch] text-[.9375rem] text-ink-soft">{t("U19 entry guidance from national federation websites and direct 2026 replies. Club/licence information describes the domestic system; visiting riders may have different requirements. The organiser's regulations always take priority. Unknown does not mean permitted or forbidden.")}</p>
    <div className={`mt-6 grid gap-x-12 gap-y-10 ${codes.length > 1 ? 'lg:grid-cols-2' : ''}`}>
      {codes.map(code=>{
        const info=COUNTRY_REQUIREMENTS[code];
        return <article key={code} className="max-w-[72ch]">
          <h4 className="yp-subheading mb-3">{countryLabel(code,code,lang)}</h4>
          {info ? <dl className="space-y-3">
            <div><dt className="font-semibold">{t('Club / team')}</dt><dd>{t(clubLabel[info.club])}</dd></div>
            <div><dt className="font-semibold">{t('Can I enter alone?')}</dt><dd>{t(soloLabel[info.solo])}</dd></div>
            <div><dt className="font-semibold">{t('Licence')}</dt><dd>{t(info.licence)}</dd></div>
            <div><dt className="font-semibold">{t('Other conditions')}</dt><dd>{t(info.note)}</dd></div>
            {info.federationEmail && <div className="yp-note">
              <dt className="font-semibold">{t('Foreign U19 riders — federation reply')}</dt>
              <dd className="mt-1">
                <span className="font-medium">{t(federationLabel[info.federationEmail.status])}</span>
                <span className="ml-1 text-ink-soft">({t('reply: {date}',{date:info.federationEmail.replyDate})})</span>
                <p className="mt-1">{t(info.federationEmail.details)}</p>
                {info.federationEmail.calendarUrl && <a href={info.federationEmail.calendarUrl} target="_blank" rel="noopener noreferrer" className="mt-2 inline-block yp-link">{t('Official event calendar')}</a>}
              </dd>
            </div>}
            <div className="pt-1"><a href={info.source} target="_blank" rel="noopener noreferrer" className="yp-link">{t('Domestic licence / club evidence')}</a></div>
          </dl> : <p>{t('No verified entry checklist in the workbook for this country. Check the national federation and each race organiser.')}</p>}
        </article>;
      })}
    </div>
  </section>;
}
