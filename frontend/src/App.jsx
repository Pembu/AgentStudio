import { useEffect, useState } from "react";
import { getInfo } from "./api.js";
import About from "./About.jsx";
import NewBuild from "./NewBuild.jsx";
import RunView from "./RunView.jsx";

// Tiny hash router: "#/" is the home page, "#/run/<id>" shows one build, "#/about" is setup help.
function useRoute() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const match = hash.match(/^#\/run\/([\w-]+)/);
  if (match) return { page: "run", id: match[1] };
  return { page: hash.startsWith("#/about") ? "about" : "home" };
}

export const go = (path) => (window.location.hash = path);

export default function App() {
  const route = useRoute();
  const [info, setInfo] = useState(null);
  useEffect(() => {
    getInfo().then(setInfo).catch(() => {});
  }, []);

  return (
    <div className="app">
      <header className="topbar">
        <a href="#/" className="brand">
          <span className="logo" aria-hidden>◆</span> Agent Studio
        </a>
        <span className="tagline">One click → a team of Claude Code agents builds your app</span>
        {route.page !== "home" && <a href="#/" className="btn btn-ghost">+ New build</a>}
        {route.page !== "about" && <a href="#/about" className="btn btn-ghost">Run it yourself</a>}
      </header>
      {info?.demo && (
        <div className="demo-banner" role="note">
          <b>Live demo:</b> the agents are simulated, so no code is written and nothing is billed. To build
          real apps, <a href="#/about">run it on your computer</a> with your own Claude account (needs Claude Code
          and a Claude plan or API key).
          {info.repo_url && <> <a href={info.repo_url} target="_blank" rel="noreferrer">Code on GitHub →</a></>}
        </div>
      )}
      {route.page === "run" ? <RunView key={route.id} id={route.id} demo={info?.demo} />
        : route.page === "about" ? <About info={info} />
        : <NewBuild />}
    </div>
  );
}
