import { Link, NavLink, Route, Routes } from "react-router";
import { ClaimPage } from "./ClaimPage";
import { QueuePage } from "./QueuePage";

export function App() {
  return (
    <div className="app">
      <header className="top">
        <Link to="/" className="brand">
          UnderCover
        </Link>
        <span className="tagline">Claims desk</span>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Queue
          </NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<QueuePage />} />
          <Route path="/claims/:claimId" element={<ClaimPage />} />
          <Route path="*" element={<p>There's no page here.</p>} />
        </Routes>
      </main>
    </div>
  );
}
