import { lazy, Suspense, useEffect, useState } from "react";
import { Link, Route, Routes, useLocation, useNavigate } from "react-router";
import { getUser, messageOf, SIGNED_OUT, signOut, type User } from "./api";
import { SignInPage } from "./pages/SignIn";
import { UploadPage } from "./pages/Upload";
import { ListSkeleton, ReviewSkeleton } from "./Skeleton";

// The review page is downloaded only when it is needed. Its skeleton is shown until then.
const ReviewPage = lazy(() => import("./pages/Review"));

export function App() {
  // undefined: not known yet. null: nobody is signed in.
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    getUser().then(setUser, (reason) => setError(messageOf(reason)));
    const forget = () => setUser(null);
    window.addEventListener(SIGNED_OUT, forget);
    return () => window.removeEventListener(SIGNED_OUT, forget);
  }, []);

  async function leave() {
    try {
      await signOut();
      setUser(null);
      navigate("/"); // the next person should not land on this person's contract
    } catch (reason) {
      setError(messageOf(reason));
    }
  }

  return (
    <>
      <Header user={user} onSignOut={leave} />
      <main className="wrap">
        {error && <p className="error" role="alert">{error}</p>}
        {user === undefined && !error && <ListSkeleton />}
        {/* The address does not change, so a link to a contract still works after signing in. */}
        {user === null && (
          <SignInPage
            onSignedIn={(signedIn) => {
              setError("");
              setUser(signedIn);
            }}
          />
        )}
        {user && (
          <Suspense fallback={<ReviewSkeleton />}>
            <Routes>
              <Route path="/" element={<UploadPage />} />
              <Route path="/documents/:id" element={<ReviewPage />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
        )}
      </main>
    </>
  );
}

function Header({ user, onSignOut }: { user?: User | null; onSignOut: () => void }) {
  const isHome = useLocation().pathname === "/";
  return (
    <header className="site-header">
      <div className="wrap">
        <Link to="/" className="brand">
          <img src="/icon.svg" alt="" width="28" height="28" />
          ClauseTrace
        </Link>
        {user && (
          <nav className="account">
            <span className="hint email">{user.email}</span>
            {!isHome && (
              <Link to="/" className="button wide-only">
                Upload a contract
              </Link>
            )}
            <button type="button" className="quiet" onClick={onSignOut}>
              Sign out
            </button>
          </nav>
        )}
      </div>
    </header>
  );
}

function NotFound() {
  return (
    <div className="empty">
      <h1>Page not found</h1>
      <Link to="/" className="button primary">
        Go to all contracts
      </Link>
    </div>
  );
}
