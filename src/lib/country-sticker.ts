/** International vehicle registration codes, where they differ from the ISO country code. */
const STICKER: Record<string, string> = {
  AD: 'AND', AT: 'A', BA: 'BIH', BE: 'B', DE: 'D', EE: 'EST', ES: 'E', FI: 'FIN', FR: 'F', GB: 'UK', HU: 'H', IE: 'IRL', IT: 'I',
  LI: 'FL', LU: 'L', ME: 'MNE', MT: 'M', MK: 'NMK', NO: 'N', PT: 'P', RS: 'SRB', SE: 'S', SI: 'SLO', RU: 'RUS', SM: 'RSM', VA: 'V', XK: 'RKS',
};
export const countrySticker = (code: string): string => STICKER[code] ?? code;
