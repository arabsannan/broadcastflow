/** Countries offered as the default for numbers written without "+".
 *  The backend accepts any two-letter code phonenumbers supports; this is a
 *  short list so the selector stays usable. Extend it as users need. */
const DEFAULT_REGION_CODES = [
  "GH", "NG", "KE", "ZA", "UG", "TZ", "CI", "SN", "CM", "RW",
  "GB", "IE", "US", "CA", "DE", "FR", "NL", "IN", "AE", "AU",
];

const regionNames = new Intl.DisplayNames(["en"], { type: "region" });

export interface CountryOption {
  code: string;
  name: string;
}

export const COUNTRY_OPTIONS: CountryOption[] = DEFAULT_REGION_CODES.map((code) => ({
  code,
  name: regionNames.of(code) ?? code,
})).sort((a, b) => a.name.localeCompare(b.name));
