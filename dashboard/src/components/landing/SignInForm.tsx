"use client";

import { LoaderCircle } from "lucide-react";
import { useActionState } from "react";

import { signIn, type SignInState } from "@/app/anmelden/actions";

const INITIAL: SignInState = { error: null, user: "" };

export function SignInForm({ next }: { next: string }) {
  const [state, action, pending] = useActionState(signIn, INITIAL);
  return (
    <form action={action} className="lp-form" noValidate>
      <input type="hidden" name="next" value={next} />
      <label className="lp-field">
        <span>Benutzername</span>
        <input name="user" autoComplete="username" defaultValue={state.user} required aria-invalid={state.error ? true : undefined} autoFocus />
      </label>
      <label className="lp-field">
        <span>Passwort</span>
        <input name="password" type="password" autoComplete="current-password" required aria-invalid={state.error ? true : undefined} />
      </label>
      {state.error ? (
        <p className="lp-error" role="alert">
          {state.error}
        </p>
      ) : null}
      <button type="submit" className="lp-submit" disabled={pending}>
        {pending ? <LoaderCircle size={16} className="spin" aria-hidden="true" /> : null}
        Anmelden
      </button>
    </form>
  );
}
