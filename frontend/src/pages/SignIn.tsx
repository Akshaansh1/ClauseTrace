import { type FormEvent, useEffect, useState } from "react";
import { isInviteRequired, messageOf, signIn, signUp, type User } from "../api";

const MIN_PASSWORD = 10; // the API checks this too

export function SignInPage({ onSignedIn }: { onSignedIn: (user: User) => void }) {
  const [isNew, setIsNew] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [code, setCode] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    // If this fails, show the field: an unnecessary code does no harm.
    isInviteRequired().then(setNeedsCode, () => setNeedsCode(true));
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onSignedIn(await (isNew ? signUp(email, password, code) : signIn(email, password)));
    } catch (reason) {
      setError(messageOf(reason));
      setBusy(false);
    }
  }

  return (
    <section className="hero sign-in">
      <div>
        <h1>Every answer, traced to its clause</h1>
        <p>ClauseTrace finds the key facts in a contract and shows the words that prove them.</p>
        <blockquote>
          <span>This Agreement shall be governed by the laws of the State of New York.</span>
        </blockquote>
        <p>
          <strong>Governing law: New York</strong>
        </p>
      </div>
      <form className="card" onSubmit={submit}>
        <h2>{isNew ? "Create your account" : "Sign in"}</h2>
        <div className="input">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>
        <div className="input">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type={visible ? "text" : "password"}
            // These names let a password manager fill in or suggest a password.
            autoComplete={isNew ? "new-password" : "current-password"}
            required
            minLength={isNew ? MIN_PASSWORD : undefined}
            maxLength={128}
            aria-describedby={isNew ? "password-help" : undefined}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          {isNew && (
            <p id="password-help" className="hint">
              At least {MIN_PASSWORD} characters. A few unrelated words work well.
            </p>
          )}
          <label className="check">
            <input
              type="checkbox"
              checked={visible}
              onChange={(event) => setVisible(event.target.checked)}
            />
            Show password
          </label>
        </div>
        {isNew && needsCode && (
          <div className="input">
            <label htmlFor="invite-code">Invite code</label>
            <input
              id="invite-code"
              autoComplete="off"
              aria-describedby="invite-help"
              value={code}
              onChange={(event) => setCode(event.target.value)}
            />
            <p id="invite-help" className="hint">
              Ask the person who runs this site for one.
            </p>
          </div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" className="primary large" disabled={busy}>
          {busy ? "One moment…" : isNew ? "Create account" : "Sign in"}
        </button>
        <p className="switch">
          {isNew ? "Already have an account?" : "New here?"}{" "}
          <button
            type="button"
            className="link"
            onClick={() => {
              setIsNew(!isNew);
              setError("");
            }}
          >
            {isNew ? "Sign in" : "Create an account"}
          </button>
        </p>
      </form>
    </section>
  );
}
