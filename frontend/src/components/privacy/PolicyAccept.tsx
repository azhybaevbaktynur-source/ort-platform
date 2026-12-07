"use client";

import React from "react";
import Link from "next/link";
import { useTranslation } from "@/lib/i18n/context";
import { Checkbox } from "@/components/ui";

/** legal-l1: two separate boxes, both required: (a) the terms and the privacy policy, (b) the separate consent to
 * processing and storage abroad (Digital Code Art. 79: a consent is never bundled with other terms). */
export interface Accepts {
  terms: boolean;
  consent: boolean;
}
export const NO_ACCEPTS: Accepts = { terms: false, consent: false };
export const allAccepted = (a: Accepts) => a.terms && a.consent;

/** A label whose `{privacy}`, `{terms}` or `{consent}` words link to the policy text, in a new tab so a form stays. */
function LinkedLabel({ labelKey }: { labelKey: string }) {
  const { lang, t } = useTranslation();
  const parts = t(labelKey).split(/(\{privacy\}|\{terms\}|\{consent\})/);
  return (
    <>
      {parts.map((part, i) => {
        const m = /^\{(privacy|terms|consent)\}$/.exec(part);
        if (!m) return <React.Fragment key={i}>{part}</React.Fragment>;
        return (
          <Link key={i} href={`/${lang}/policies/${m[1]}`} target="_blank" rel="noopener" className="font-semibold text-brand-700 underline underline-offset-2">
            {t(`privacy.accept.${m[1]}`)}
          </Link>
        );
      })}
    </>
  );
}

/** "I accept the terms and the privacy policy" and, separately, "I consent to the processing of my data, including
 * storage abroad". `only="consent"` shows the consent box alone (giving it again after a withdrawal). */
export function PolicyAccept({ value, onChange, required = false, error, id, only }: {
  value: Accepts;
  onChange: (v: Accepts) => void;
  required?: boolean;
  error?: React.ReactNode;
  id?: string;
  only?: "consent";
}) {
  const termsShown = only !== "consent";
  const errorOnTerms = termsShown && !value.terms; // the error sits under the first box still unticked
  return (
    <div data-testid="policy-accept">
      {termsShown && (
        <Checkbox id={id} name="accept-terms" label={<LinkedLabel labelKey="privacy.accept.label" />} checked={value.terms} required={required}
          error={errorOnTerms ? error : undefined} onChange={(e) => onChange({ ...value, terms: e.target.checked })} />
      )}
      <Checkbox id={id && termsShown ? `${id}-consent` : id} name="accept-consent" label={<LinkedLabel labelKey="privacy.accept.consentLabel" />}
        checked={value.consent} required={required} error={errorOnTerms ? undefined : error}
        onChange={(e) => onChange({ ...value, consent: e.target.checked })} />
    </div>
  );
}
