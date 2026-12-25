import { createFileRoute } from '@tanstack/react-router';
import { SiteFooter } from '@/components/SiteFooter';
import { SiteHeader } from '@/components/SiteHeader';
import { SeasonRidge } from '@/components/SeasonProfile';
import { useState, type FormEvent } from 'react';
import { ArrowLeft, Github } from 'lucide-react';
import { REPORT_TYPES, type ReportType } from '@/lib/issue-report';
import { langFromSearch, useLang, validateLangSearch, withLang, type Lang } from '@/lib/i18n';
import { tr, useT } from '@/lib/translate';

type ReportSearch = { raceId?: string; raceName?: string; lang?: Lang };
const GITHUB_NEW_ISSUE = 'https://github.com/oskarberlec-maker/young-peloton/issues/new';

export const Route = createFileRoute('/report')({
  validateSearch: (search: Record<string, unknown>): ReportSearch => ({
    ...(typeof search['raceId'] === 'string' && search['raceId'].length <= 180 ? { raceId: search['raceId'] } : {}),
    ...(typeof search['raceName'] === 'string' && search['raceName'].length <= 200 ? { raceName: search['raceName'] } : {}),
    ...validateLangSearch(search),
  }),
  head: ({ match }) => {
    const lang = langFromSearch(match.search);
    return {
      meta: [
        { title: tr('Report incorrect race information | Young Peloton', lang) },
        { name: 'description', content: tr('Report a mistake in the European U19 cycling race calendar with a link to official evidence via GitHub Issues.', lang) },
        { name: 'robots', content: 'noindex,follow' },
      ],
      links: [{ rel: 'canonical', href: 'https://www.youngpeloton.eu/report' }],
    };
  },
  component: ReportPage,
});

function ReportPage() {
  const { raceId = '', raceName = '' } = Route.useSearch();
  const t = useT();
  const { lang } = useLang();
  const [id, setId] = useState(raceId);
  const [name, setName] = useState(raceName);
  const [kind, setKind] = useState<ReportType>('Wrong date');
  const [description, setDescription] = useState('');
  const [proofUrl, setProofUrl] = useState('');

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    // GitHub's issue form requires an authenticated user to confirm the post.
    // No administrator credentials or user-entered details are sent to a server.
    const raceId = id.trim();
    const raceName = name.trim();
    const body = [
      '### Race',
      raceName,
      '',
      '### Race ID',
      raceId || 'Not supplied',
      '',
      ...(raceId ? ['### Young Peloton race page', 'https://www.youngpeloton.eu/race/' + encodeURIComponent(raceId), ''] : []),
      '### What is incorrect?',
      kind,
      '',
      '### Suggested correction',
      description.trim(),
      '',
      '### Link to official evidence',
      proofUrl.trim(),
      '',
      '---',
      'Reported through the Young Peloton website. Please verify the source before editing race data.',
    ].join('\n');
    const params = new URLSearchParams({
      title: '[Race correction] ' + raceName + ' — ' + kind,
      body,
    });
    window.location.assign(GITHUB_NEW_ISSUE + '?' + params.toString());
  };

  return <main className="min-h-screen bg-background text-foreground">
    <SiteHeader>
      <div className="yp-wrap yp-page-title">
        <a href={withLang('/', lang)} className="inline-flex min-h-11 items-center gap-1.5 font-semibold underline decoration-2 underline-offset-4"><ArrowLeft size={17} aria-hidden="true" /> {t('Back to races')}</a>
        <h1 className="yp-title yp-title-long">{t('Report incorrect race information')}</h1>
        <p className="yp-hero-text">{t("Found an incorrect date, category, cancellation or other mistake? Describe it below and include a link to official evidence. We'll prepare a GitHub issue for you.")}</p>
      </div>
      <SeasonRidge />
    </SiteHeader>
    <div className="yp-wrap pb-6 pt-10">
      <form onSubmit={submit} className="max-w-3xl space-y-6">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block font-semibold">{t('Race name')} <span className="text-flamme">*</span>
            <input required maxLength={200} minLength={3} value={name} onChange={e => setName(e.target.value)} placeholder={t('e.g. Course de la Paix Juniors')} className="yp-field mt-1.5 font-normal"/>
          </label>
          <label className="block font-semibold">{t('Race ID')} <span className="font-normal text-ink-soft">{t('(optional)')}</span>
            <input maxLength={180} value={id} onChange={e => setId(e.target.value)} placeholder={t('Automatically filled from race page')} className="yp-field mt-1.5 font-normal"/>
          </label>
        </div>
        <label className="block font-semibold">{t('What is incorrect?')} <span className="text-flamme">*</span>
          <select value={kind} onChange={e => setKind(e.target.value as ReportType)} className="yp-field mt-1.5 font-normal">
            {REPORT_TYPES.map(type => <option key={type} value={type}>{t(type)}</option>)}
          </select>
        </label>
        <label className="block font-semibold">{t('What should the correct information be?')} <span className="text-flamme">*</span>
          <textarea required minLength={12} maxLength={1800} rows={4} value={description} onChange={e => setDescription(e.target.value)}
            placeholder={t('Explain the error and provide the correct date, category or detail.')} className="yp-field mt-1.5 resize-y font-normal"/>
        </label>
        <label className="block font-semibold">{t('Link to official evidence')} <span className="text-flamme">*</span>
          <input required type="url" pattern="https://.*" maxLength={1500} value={proofUrl} onChange={e => setProofUrl(e.target.value)}
            placeholder="https://organizer.example.com/official-race-announcement"
            className="yp-field mt-1.5 font-normal"/>
          <span className="mt-1.5 block text-[.9375rem] font-normal text-ink-soft">
            {t('Please link to the organizer, national federation or another publicly accessible source.')}
          </span>
        </label>
        <p className="yp-note">
          {t('Clicking the button opens a pre-filled GitHub issue.')} <strong>{t('You must sign in to GitHub and click “Submit new issue” there')}</strong> {t("to finish reporting. GitHub issues are public, so don't include private information.")}
        </p>
        <button type="submit" className="yp-button yp-button-solid w-full sm:w-auto">
          <Github size={16}/> {t('Continue to GitHub')}
        </button>
      </form>
    </div>
    <SiteFooter />
  </main>;
}
