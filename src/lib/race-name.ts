/**
 * Display-only normalisation of official race and venue names.
 * Source records stay untouched (identity matching, saved-race snapshots and
 * reports keep the published spelling); only the text shown to riders changes.
 *
 * Many federation calendars publish names in capitals ("VOLTA CASTELLO",
 * "15° G.P.  F.W.R. BARON - VENETO - ITALIA"). Those are converted to title case,
 * keeping acronyms, roman numerals, ordinals and lower-case particles.
 */

const ACRONYMS = new Set([
  'U15', 'U17', 'U19', 'U21', 'U23', 'UCI', 'UEC', 'GP', 'GPS', 'MJ', 'WJ', 'ME', 'WE', 'CN', 'NK', 'NC', 'TT', 'ITT',
  'TTT', 'CLM', 'FFC', 'FCI', 'RFEC', 'KNWU', 'KZS', 'BDR', 'DCU', 'SC', 'UC', 'VC', 'CC', 'AC', 'ASD', 'SSD', 'US',
  'USD', 'ASC', 'BMX', 'MTB', 'VTT', 'BTT', 'LVM', 'SPIE', 'BZH', 'CFA', 'CSD', 'RSC', 'KSV', 'RSV', 'MSV', 'TJ', 'XC',
]);

// Lower-case connecting words in the main race languages (not at the start of a name).
const PARTICLES = new Set([
  'a', 'al', 'alla', 'als', 'am', 'an', 'and', 'aux', 'bei', 'd', 'da', 'dal', 'de', 'dei', 'del', 'della', 'delle',
  'dello', 'degli', 'den', 'der', 'des', 'di', 'do', 'dos', 'du', 'e', 'el', 'en', 'et', 'het', 'i', 'im', 'in', 'l',
  'la', 'las', 'le', 'les', 'lo', 'los', 'of', 'op', 'per', 'sul', 'sulla', 'sur', 'the', 'und', 'van', 'von', 'y', 'zu',
  'zum', 'zur', 'na', 'pri', 'v', 'z', 'za', 'ob',
]);

// Real words that happen to be valid roman numerals.
const NOT_ROMAN = new Set(['MIX', 'MIL', 'LID', 'DID', 'MID', 'DIM', 'VIC', 'CID', 'CIVIL', 'MILD', 'DC']);
const ROMAN =/^(?=[MDCLXVI])M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$/;
const LETTER = /\p{L}/u;
const VOWEL = /[aeiouyàáâäãåæèéêëìíîïòóôöõøùúûüýÿœ]/iu;
const UPPER = /\p{Lu}/u;
const LOWER = /\p{Ll}/u;

function letters(value: string) {
  let upper = 0, lower = 0;
  for (const ch of value) {
    if (UPPER.test(ch)) upper++;
    else if (LOWER.test(ch)) lower++;
  }
  return { upper, lower };
}

/** True when a name is written (almost) entirely in capitals. */
export function isShouting(value: string): boolean {
  const { upper, lower } = letters(value);
  return upper >= 4 && lower <= upper * 0.1;
}

const capitalise = (word: string) => {
  const lower = word.toLocaleLowerCase();
  const first = [...lower].findIndex(ch => LETTER.test(ch));
  if (first < 0) return lower;
  const chars = [...lower];
  chars[first] = chars[first]!.toLocaleUpperCase();
  return chars.join('');
};

function titleWord(word: string, index: number): string {
  if (!LETTER.test(word)) return word;
  // Ordinals: 27ÈME → 27ème, 2ND → 2nd.
  const ordinal = /^(\d+)(\p{L}{1,4})([.,;:)]*)$/u.exec(word);
  if (ordinal && !ACRONYMS.has(word.replace(/[^\p{L}\d]/gu, ''))) {
    return ordinal[1]! + ordinal[2]!.toLocaleLowerCase() + ordinal[3]!;
  }
  // Keep dotted abbreviations (G.P., F.W.R., S.C.) and words with digits (KH7, E3, U19).
  if (/\d/.test(word) || /^(\p{L}\.)+\p{L}?\.?$/u.test(word)) return word;
  const bare = word.replace(/[^\p{L}\d]/gu, '');
  if (ACRONYMS.has(bare)) return word;
  if (bare.length > 1 && ROMAN.test(bare) && !PARTICLES.has(bare.toLowerCase()) && !NOT_ROMAN.has(bare)) return word;
  // Belgian province and similar codes: (VB), (A).
  if (/^\(\p{Lu}{1,2}\)[,.;]?$/u.test(word)) return word;
  // Numbering glued to a word: IV.LEGUTIOKO → IV.Legutioko.
  if (/^\p{L}+\.\p{L}/u.test(word)) return word.split('.').map((part, i) => titleWord(part, i === 0 ? index : 0)).join('.');
  // Elided articles: L'EURE → L'Eure, D'ÉCOUVES → d'Écouves.
  const elided = /^([\p{L}])(['’´])(.+)$/u.exec(word);
  if (elided) {
    const article = index === 0 ? elided[1]!.toLocaleUpperCase() : elided[1]!.toLocaleLowerCase();
    return article + elided[2] + titleWord(elided[3]!, 1).replace(/^\p{Ll}/u, c => c.toLocaleUpperCase());
  }
  if (index > 0 && /^\p{L}/u.test(word) && PARTICLES.has(bare.toLowerCase())) return word.toLocaleLowerCase();
  // Short consonant-only abbreviations: BK, SM, CNR, WCS.
  if (bare.length <= 3 && !VOWEL.test(bare)) return word;
  // Hyphenated words: SAINT-LAURENT → Saint-Laurent, SEINE-ET-MARNE → Seine-et-Marne.
  return word.split('-').map((part, i) => {
    if (!part) return part;
    if (i > 0 && PARTICLES.has(part.toLowerCase())) return part.toLocaleLowerCase();
    return capitalise(part);
  }).join('-');
}

// A word after a dash starts a new part of the name ("… - El Mirador").
const titleCase = (text: string) => text.split(' ')
  .map((word, i, words) => titleWord(word, i === 0 || /^[-–—]$/.test(words[i - 1] ?? '') ? 0 : i)).join(' ');

/** All-caps words of four or more letters inside an otherwise normal name. */
function softenCapitals(text: string): string {
  return text.split(' ').map((word, i) => {
    const bare = word.replace(/[^\p{L}]/gu, '');
    if (bare.length < 4 || /\d/.test(word) || ACRONYMS.has(bare) || letters(bare).lower > 0) return word;
    if (ROMAN.test(bare) && !NOT_ROMAN.has(bare)) return word;
    return titleWord(word, i);
  }).join(' ');
}

function normalise(value: string): string {
  const clean = tidy(value);
  if (isShouting(clean)) return titleCase(clean);
  // Mixed names: convert shouting segments ("Classic Région Sud U19 - HAUTES ALPES - LE DEVOLUY")
  // and isolated capitalised words ("TROPHEE Louison BOBET").
  return clean.split(/(\s[-–—]\s)/).map(segment => {
    if (/^\s[-–—]\s$/.test(segment)) return segment;
    const longWords = segment.split(' ').some(word => word.replace(/[^\p{L}]/gu, '').length > 3);
    return isShouting(segment) && longWords ? titleCase(segment) : softenCapitals(segment);
  }).join('');
}

function tidy(value: string): string {
  return value.replace(/\s+/g, ' ').replace(/\s+([,.;:])/g, '$1').replace(/\(\s+/g, '(').replace(/\s+\)/g, ')').trim();
}

/** Uniform display of an official race name. */
export function displayRaceName(name: string | null | undefined): string {
  return name ? normalise(name) : '';
}

/** Uniform display of a venue ("CASTELLON (CASTELLON)" → "Castellon (Castellon)"). */
export function displayPlace(place: string | null | undefined): string {
  return place ? normalise(place) : '';
}
