import { ArrowUpRight } from 'lucide-react';
import { RACE_ENTRY } from '@/lib/race-entry';
import { useT } from '@/lib/translate';

// Only explicitly categorized planning links are published. The legacy
// auxiliary archive mixes calendar evidence with result portals.
export function RaceSourceLinks({raceId}:{raceId:string}) {
  const t = useT();
  const entry = RACE_ENTRY[raceId];
  const links = [
    {url: entry?.technicalGuideUrl, label: 'Technical guide'},
    {url: entry?.registrationUrl, label: 'Registration'},
  ].filter((link): link is {url:string;label:string} =>
    typeof link.url === 'string' && /^https?:\/\//i.test(link.url));
  if (!links.length) return <p className="mt-2 text-[.9375rem]">
    {t('No separate technical guide or registration link is available. Consult the official race source.')}
  </p>;
  return <div className="mt-2 flex flex-wrap gap-5">
    {links.map(({url,label}) => <a key={label} href={url} target="_blank"
      rel="noopener noreferrer" className="inline-flex min-h-11 items-center gap-1 yp-link">
      {t(label)}<ArrowUpRight size={16} aria-hidden="true"/>
    </a>)}
  </div>;
}
