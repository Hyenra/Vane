import tr from "./tr.json";
import en from "./en.json";
import type { LanguageId } from "../types";

type Dict = Record<string, string>;

const DICTS: Record<"tr" | "en", Dict> = { tr, en };

export function resolveLocale(pref: LanguageId, systemLocale: "tr" | "en"): "tr" | "en" {
  if (pref === "tr" || pref === "en") return pref;
  return systemLocale;
}

export function createTranslator(locale: "tr" | "en") {
  const dict = DICTS[locale] ?? DICTS.en;
  return (key: string, vars?: Record<string, string | number>): string => {
    let text = dict[key] ?? DICTS.en[key] ?? key;
    if (vars) {
      for (const [k, v] of Object.entries(vars)) {
        text = text.replace(`{${k}}`, String(v));
      }
    }
    return text;
  };
}
