// "Run it yourself": what you need to use Agent Studio for real, and what it works with.

const REQUIREMENTS = [
  ["Claude Code", "The claude command, installed and logged in. Every agent is a Claude Code process."],
  ["A Claude plan or API key", "Claude Pro, Max, Team or Enterprise, or an Anthropic API key. Builds use your own plan's limits or are billed to your key."],
  ["Python 3.10+", "Runs the Agent Studio server."],
  ["Node.js 20.19+", "Builds the UI. Node 22 is recommended."],
  ["git", "Optional. Each agent's work is saved as a commit."],
];

// [what, status, note]: status is "yes", "partial" or "no"
const COMPATIBILITY = [
  ["AI agents", null],
  ["Claude Code with a Claude subscription", "yes", "Pro, Max, Team or Enterprise"],
  ["Claude Code with an Anthropic API key", "yes", "Billed per token"],
  ["Claude Code via Amazon Bedrock or Google Vertex AI", "partial", "Supported by Claude Code; not tested here"],
  ["Gemini CLI, OpenAI Codex, GitHub Copilot, others", "no", "Not yet; on the roadmap"],
  ["Operating systems", null],
  ["macOS", "yes", "Tested"],
  ["Linux", "yes", "Tested in the Docker image"],
  ["Windows", "partial", "Use WSL 2 or Docker; not tested natively"],
  ["Stacks agents can build and test", null],
  ["Python (FastAPI, Django, Flask)", "yes", "Needs python3"],
  ["JavaScript / TypeScript (React, Vue, Svelte, Angular, Express, NestJS)", "yes", "Needs Node.js"],
  ["Java, Go, C#, Rust, Ruby, PHP", "partial", "Needs that toolchain installed; otherwise agents write the code but can't build it"],
];

const ICON = { yes: "✓", partial: "◐", no: "✗" };
const LABEL = { yes: "Supported", partial: "Partly supported", no: "Not supported" };

export default function About({ info }) {
  const repo = info?.repo_url;
  return (
    <main className="about">
      <section className="card">
        <h1>Run Agent Studio yourself</h1>
        {info?.demo && (
          <p>
            This website is a <b>demo</b>: the agents are simulated, so no code is written and nothing is billed.
            To build real apps, download the code and run it on your own computer with your own Claude account.
          </p>
        )}
        <h2>You'll need</h2>
        <ul className="req-list">
          {REQUIREMENTS.map(([name, note]) => (
            <li key={name}><b>{name}</b> <span className="muted">{note}</span></li>
          ))}
        </ul>
        <h2>Set up</h2>
        <pre className="cmd">{`git clone ${repo ?? "https://github.com/Pembu/AgentStudio"}.git
cd AgentStudio
./start.sh`}</pre>
        <p className="muted">
          Then open http://127.0.0.1:8765. The first start installs the packages and builds the UI.
          If <code>claude</code> isn't installed, follow the{" "}
          <a href="https://docs.claude.com/en/docs/claude-code/setup" target="_blank" rel="noreferrer">Claude Code setup guide</a>{" "}
          and run <code>claude</code> once to log in.
        </p>
        {repo && (
          <a className="btn btn-primary" href={repo} target="_blank" rel="noreferrer">View the code on GitHub</a>
        )}
      </section>

      <section className="card">
        <h2>Compatibility</h2>
        <table className="compat">
          <tbody>
            {COMPATIBILITY.map(([what, status, note]) =>
              status === null ? (
                <tr key={what} className="compat-group"><th colSpan={3}>{what}</th></tr>
              ) : (
                <tr key={what}>
                  <td className={`compat-${status}`} title={LABEL[status]}>
                    <span aria-hidden>{ICON[status]}</span><span className="sr-only">{LABEL[status]}</span>
                  </td>
                  <td>{what}</td>
                  <td className="muted">{note}</td>
                </tr>
              ),
            )}
          </tbody>
        </table>
        <p className="muted compat-key">✓ supported · ◐ partly supported · ✗ not supported</p>
      </section>
    </main>
  );
}
