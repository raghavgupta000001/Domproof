import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { createRoot } from "react-dom/client";
import {
  Sparkles,
  BriefcaseBusiness,
  ChartNoAxesCombined,
  Activity,
  ArrowRight,
  ArrowUpRight,
  Blocks,
  BookOpen,
  CalendarCheck,
  Check,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  Clock3,
  Copy,
  ExternalLink,
  FlaskConical,
  GitBranch,
  GitFork,
  History,
  Inbox,
  LayoutGrid,
  ListFilter,
  Menu,
  Package,
  Play,
  Plus,
  RotateCcw,
  Search,
  ShieldCheck,
  TableProperties,
  Timer,
  TrainFront,
  Workflow,
  X,
  AlertCircle,
  LoaderCircle,
} from "lucide-react";
import "@fontsource-variable/inter/index.css";
import "./styles.css";
import measuredCosts from "./baseline.json";
const baseline: { site: string; tokens: number }[] = measuredCosts;

const sites = {
  github: {
    name: "GitHub repositories",
    desc: "Find public projects by topic and language.",
    icon: GitFork,
    kind: "Live",
    default: "task queues language:Python",
  },
  pypi: {
    name: "PyPI package",
    desc: "Look up a Python package and its version.",
    icon: Package,
    kind: "Live",
    default: "fastapi",
  },
  rail: {
    name: "Indian Railways",
    desc: "Find a reserved train name by its five-digit number.",
    icon: TrainFront,
    kind: "Live",
    default: "12002",
  },
  jobs: {
    name: "Python Job Board",
    desc: "Search titles on Python.org’s first jobs page. Use latest for all titles.",
    icon: BriefcaseBusiness,
    kind: "Live",
    default: "intern",
  },
  booking: {
    name: "Room booking",
    desc: "Review a reservation before submitting it.",
    icon: CalendarCheck,
    kind: "Simulation",
    default: "",
  },
  lab: {
    name: "Selector repair",
    desc: "Test how a workflow handles a changed page.",
    icon: FlaskConical,
    kind: "Simulation",
    default: "robotics",
  },
  timetable: {
    name: "My timetable",
    desc: "Read a schedule in an isolated test account.",
    icon: TableProperties,
    kind: "Simulation",
    default: "",
  },
  wikipedia: {
    name: "Wikipedia search",
    desc: "Look up articles on English Wikipedia.",
    icon: BookOpen,
    kind: "Live",
    default: "Machine learning",
  },
};
type Site = keyof typeof sites;
type Version = {
  site: Site;
  version: number;
  label: string;
  reason: string;
  created: string;
};
type Booking = { room: string; date: string; time: string; seats: number };
type Run = {
  id: string;
  site: Site;
  state: string;
  version: number;
  created: string;
  started: string;
  finished: string;
  attempt: number;
  calls: number;
  tokens: number;
  cloud_calls: number;
  cloud_reserved_usd: number;
  cloud_usage?: {
    model: string;
    elapsed_ms: number;
    totalTokenCount?: number;
    http_status?: number;
  };
  request: {
    query: string;
    natural: boolean;
    limit: number;
    booking?: Booking;
    case: string;
  };
  patch?: {
    from?: string;
    to?: string;
    method?: string;
    plan?: { steps: { op: string; arg: string }[] };
    rehearsal?: { query: string; limit: number };
  };
  result?: { name: string; url?: string }[];
  error?: string;
  expires?: string;
  token?: string;
};
type Step = { seq: number; name: string; ms: number; created: string };
const labels: Record<string, string> = {
  completed: "Completed",
  failed: "Failed",
  running: "Running",
  awaiting_approval: "Needs approval",
  expired: "Expired",
  denied: "Denied",
  cancelled: "Cancelled",
  queued: "Queued",
  needs_review: "Needs review",
};
const reasons: Record<string, string> = {
  EMPTY_TEACHING_RESULT:
    "Try a public query with at least one result. Nothing was saved.",
  REHEARSAL_FAILED:
    "The second lookup could not reproduce the workflow. Nothing was saved.",
  UNSUPPORTED_REQUEST:
    "Try a public lookup such as “Find Python jobs for intern”.",
  NEED_TOPIC: "Include the topic you want to search for.",
  CLARIFY_REQUEST: "Specify one search topic and the number of results.",
  INVALID_PACKAGE: "Use the package name only, for example fastapi.",
  HTTP_429: "This website rate-limited the request. Try again later.",
  HTTP_404: "No matching page was found.",
  HTTP_503: "The site is temporarily unavailable.",
  WRONG_DESTINATION:
    "The control opened the wrong result type. No change was saved.",
  SELECTOR_DRIFT:
    "The expected control changed. Review the page and retry with repair enabled.",
  AMBIGUOUS_CONTROL:
    "Multiple fields matched. The runner stopped before choosing.",
  ACCESS_CHALLENGE: "The page needs a manual check. The browser stopped.",
  OLLAMA_UNAVAILABLE_OR_INVALID:
    "Local model unavailable. Check the worker connection to Ollama.",
  FIVE_DIGIT_TRAIN_NUMBER:
    "Enter a five-digit train number, including any leading zero.",
  NO_EXACT_TRAIN_MATCH:
    "The railway site did not return a unique match for that number.",
  TRAIN_SUGGESTIONS_UNAVAILABLE:
    "The railway site did not return suggestions in time.",
  BUDGET_EXHAUSTED: "The worker has used its configured reservation budget.",
  CONFIGURE_GEMINI_KEY_AND_MODEL:
    "The worker has no configured Gemini fallback. Retry with cloud assistance disabled.",
  FIELD_CONFIRMATION_UNAVAILABLE: "No known field was available to confirm.",
  FIELD_DISAGREEMENT:
    "Gemini did not confirm the expected field. The run stopped.",
  CLOUD_TIMEOUT:
    "Gemini did not respond in time. The call was reserved and the run stopped.",
  CLOUD_INCOMPLETE_RESPONSE:
    "Gemini returned an incomplete response. No change was saved.",
  CLOUD_UNAVAILABLE_OR_INVALID:
    "The provider did not return a usable suggestion. No change was saved.",
  TIMEOUT: "The page did not finish loading in time.",
};
const pages = {
  Overview: LayoutGrid,
  Runs: History,
  Insights: ChartNoAxesCombined,
  Schedules: Clock3,
  Workflows: Workflow,
  Approvals: ClipboardCheck,
};
type Page = keyof typeof pages;
const day = (s: string) =>
  new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short" });
const clock = (s: string) =>
  new Date(s).toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
const duration = (r: Run) =>
  r.started && r.finished
    ? new Date(r.finished).getTime() - new Date(r.started).getTime()
    : null;
const seconds = (n: number | null) =>
  n === null ? "—" : (n / 1000).toFixed(1) + "s";
const desc = (r: Run) =>
  r.request.booking?.room || r.request.query || "Synthetic schedule";
const waiting = (r: Run) => r.state === "awaiting_approval";
const active = (r: Run) =>
  ["queued", "running", "awaiting_approval"].includes(r.state);
async function api(path: string, body?: unknown, key?: string) {
  const resp = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(key ? { "Idempotency-Key": key } : {}),
          },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await resp.json();
  if (!resp.ok)
    throw Error(data.error?.replaceAll("_", " ") || "Request failed");
  return data;
}
function Badge({ s }: { s: string }) {
  return (
    <span className={"badge " + s}>
      <i />
      {labels[s]}
    </span>
  );
}
function Mark({ site }: { site: Site }) {
  const Icon = sites[site].icon;
  return (
    <span className={"mark " + site}>
      {site === "github" ? (
        <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor">
          <path d="M12 1a11 11 0 0 0-3.48 21.43c.55.1.75-.24.75-.53v-2.06c-3.06.66-3.7-1.3-3.7-1.3-.5-1.27-1.22-1.61-1.22-1.61-1-.69.07-.68.07-.68 1.1.08 1.69 1.14 1.69 1.14.98 1.68 2.58 1.2 3.21.92.1-.71.39-1.2.7-1.47-2.44-.28-5.01-1.22-5.01-5.44 0-1.2.43-2.19 1.13-2.96-.11-.28-.49-1.4.11-2.92 0 0 .93-.3 3.03 1.13a10.5 10.5 0 0 1 5.52 0c2.1-1.43 3.02-1.13 3.02-1.13.61 1.52.23 2.64.12 2.92.71.77 1.14 1.76 1.14 2.96 0 4.23-2.58 5.16-5.03 5.43.4.35.75 1.02.75 2.06v3.01c0 .29.2.64.76.53A11 11 0 0 0 12 1Z" />
        </svg>
      ) : (
        <Icon size={20} />
      )}
    </span>
  );
}
function Overlay({
  close,
  children,
  drawer = false,
}: {
  close: () => void;
  children: ReactNode;
  drawer?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className={drawer ? "drawer" : ""}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="pane">
        <button className="close" aria-label="Close" onClick={close}>
          <X size={18} />
        </button>
        {children}
      </div>
    </dialog>
  );
}
type Schedule = {
  id: string;
  spec: {
    request: Run["request"] & { site: Site };
    every_minutes: number | null;
  };
  next_at: string;
  last_run: string | null;
};

function PairClient({ close }: { close: () => void }) {
  const [token, setToken] = useState(""),
    [status, setStatus] = useState("");
  async function change(action: "issue" | "revoke") {
    try {
      const data = await api("client/" + action, {});
      setToken(data.token || "");
      setStatus(
        action === "issue"
          ? "Token created. Copy it before closing."
          : "Access revoked.",
      );
    } catch (e) {
      setStatus((e as Error).message);
    }
  }
  return (
    <Overlay close={close}>
      <h2>Connect an MCP client</h2>
      <p>
        Give a trusted client 24 hours to request typed workflows and read MCP
        run results in this workspace. Booking approvals stay here.
      </p>
      <div className="bookingbox">
        <b>DOMPROOF_MCP_TOKEN</b>
        <p>
          Set this variable in the local client environment. Creating a new
          token revokes the previous one.
        </p>
        {token && (
          <button
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(token);
                setStatus("Copied to clipboard.");
              } catch {
                setStatus("Clipboard unavailable. Allow access and retry.");
              }
            }}
          >
            <Copy size={15} />
            Copy token
          </button>
        )}
      </div>
      <p role="status">{status}</p>
      <div className="actions">
        <button onClick={() => change("revoke")}>Revoke access</button>
        <button className="primary" onClick={() => change("issue")}>
          Create token
        </button>
      </div>
    </Overlay>
  );
}

function Composer({
  teach,
  draft,
  initial,
  close,
  done,
  schedule,
  recurring,
}: {
  teach: boolean;
  recurring: boolean;
  draft?: Draft;
  schedule: () => void;
  initial: Site;
  close: () => void;
  done: (id: string) => void;
}) {
  const [repair, setRepair] = useState(false),
    [later, setLater] = useState(recurring),
    [site, set] = useState(initial),
    [busy, lock] = useState(false),
    [error, warn] = useState(""),
    [scenario, choose] = useState("alias");
  const key = useRef(crypto.randomUUID());
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    lock(true);
    warn("");
    const f = Object.fromEntries(new FormData(e.currentTarget));
    const data = {
      site,
      teach,
      query: String(f.query || "").trim(),
      limit: Number(f.limit || 1),
      case: f.case || "clean",
      repair: !!f.repair,
      cloud: f.cloud === "confirm" ? "confirm" : f.cloud === "fallback",
      booking: f.room
        ? { room: f.room, date: f.date, time: f.time, seats: Number(f.seats) }
        : null,
    };
    try {
      if (later && site !== "booking") {
        await api(
          "schedules",
          {
            request: data,
            start_at: new Date(String(f.start)).toISOString(),
            every_minutes: Number(f.every) || null,
          },
          key.current,
        );
        schedule();
        return;
      }
      const r = await api("runs", data, key.current);
      done(r.id);
    } catch (e) {
      warn((e as Error).message);
      lock(false);
    }
  }
  return (
    <Overlay close={close}>
      <h2>{teach ? "Teach workflow" : draft ? "Review lookup" : "New run"}</h2>
      <p>
        {teach
          ? "Run a public lookup and verify its steps with a second input. Review the plan before saving it. No AI calls."
          : draft
            ? "Check the public input before running or scheduling it."
            : "Choose a workflow and review its inputs."}
      </p>
      <form
        onSubmit={submit}
        onChange={() => (key.current = crypto.randomUUID())}
      >
        <label>
          Workflow
          <select
            value={site}
            onChange={(e) => {
              set(e.target.value as Site);
              setRepair(false);
            }}
          >
            {Object.entries(sites)
              .filter(([, v]) => !teach || v.kind === "Live")
              .map(([k, v]) => (
                <option value={k} key={k}>
                  {v.name}
                </option>
              ))}
          </select>
        </label>
        <div className="context">
          <Mark site={site} />
          <span>
            {sites[site].desc}{" "}
            {sites[site].kind === "Live"
              ? "Public data only."
              : "No external changes."}
          </span>
        </div>
        <div key={site}>
          {sites[site].default && (
            <label>
              {site === "rail"
                ? "Train number"
                : site === "pypi"
                  ? "Package name"
                  : site === "jobs"
                    ? "Job title keyword"
                    : "Search query"}
              <input
                name="query"
                pattern={site === "rail" ? "[0-9]{5}" : undefined}
                required
                maxLength={120}
                defaultValue={
                  draft?.site === site ? draft.query : sites[site].default
                }
              />
            </label>
          )}
          {["github", "wikipedia", "lab", "jobs"].includes(site) && (
            <label>
              Maximum results
              <select
                name="limit"
                defaultValue={draft?.site === site ? (draft.limit ?? 5) : 5}
              >
                {[1, 2, 3, 4, 5].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
          )}
          {site === "lab" && (
            <label>
              Page condition
              <select
                name="case"
                value={scenario}
                onChange={(e) => choose(e.target.value)}
              >
                {Object.entries({
                  alias: "Renamed field · known alias",
                  rename: "New field · local repair",
                  duplicate: "Duplicate controls",
                  wrong: "Wrong destination",
                  empty: "No results",
                  challenge: "Access challenge",
                  "503": "Service unavailable",
                  clean: "Original page",
                }).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
          )}
          {!teach && ["lab", "github"].includes(site) && (
            <label className="check" key={scenario}>
              <input
                type="checkbox"
                name="repair"
                onChange={(e) => setRepair(e.target.checked)}
                defaultChecked={
                  site === "lab" && ["rename", "wrong"].includes(scenario)
                }
              />{" "}
              Allow local AI repair if known labels fail
            </label>
          )}
          {!teach && ["jobs", "pypi"].includes(site) && (
            <label className="check">
              <input type="checkbox" name="repair" defaultChecked />
              Verify an alternate heading if the page layout changes
            </label>
          )}
          {site === "github" && repair && !later && (
            <label>
              Gemini assistance
              <select name="cloud" defaultValue="off">
                <option value="off">Off</option>
                <option value="fallback">
                  Only if local AI cannot select the field
                </option>
                <option value="confirm">
                  Confirm the known field on this run
                </option>
              </select>
              <small>
                Up to one paid call using fixed field keywords. Confirmation
                stops if the field is unknown or Gemini disagrees.
              </small>
            </label>
          )}
          {site === "booking" && (
            <>
              <label>
                Room
                <select name="room">
                  <option>Atlas Hall</option>
                  <option>Orion Hall</option>
                </select>
              </label>
              <div className="pair">
                <label>
                  Date
                  <input
                    type="date"
                    required
                    name="date"
                    defaultValue={new Date(Date.now() + 86400000)
                      .toISOString()
                      .slice(0, 10)}
                  />
                </label>
                <label>
                  Time
                  <input
                    type="time"
                    name="time"
                    required
                    defaultValue="14:00"
                  />
                </label>
              </div>
              <label>
                Seats
                <input
                  name="seats"
                  type="number"
                  min="1"
                  max="40"
                  required
                  defaultValue="12"
                />
              </label>
              <small>
                Requires your approval within 10 minutes of preview.
              </small>
            </>
          )}
        </div>
        {!teach && site !== "booking" && (
          <>
            <label className="check">
              <input
                type="checkbox"
                checked={later}
                onChange={(e) => setLater(e.target.checked)}
              />{" "}
              Schedule for later
            </label>
            {later && (
              <>
                <label>
                  First run · local time
                  <input name="start" type="datetime-local" required />
                </label>
                <label>
                  Repeat
                  <select name="every" defaultValue={draft ? 1440 : 0}>
                    <option value="0">Once</option>
                    <option value="60">Hourly</option>
                    <option value="1440">Every 24 hours</option>
                    <option value="10080">Every 7 days</option>
                  </select>
                </label>
              </>
            )}
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button type="button" onClick={close}>
            Cancel
          </button>
          <button className="primary" disabled={busy}>
            {busy ? <LoaderCircle className="spin" /> : <Play size={15} />}
            {teach
              ? "Record and verify"
              : later && site !== "booking"
                ? "Schedule run"
                : "Start run"}
          </button>
        </div>
      </form>
    </Overlay>
  );
}
function Inspector({
  replay,
  id,
  close,
  refresh,
  versions,
}: {
  id: string;
  close: () => void;
  refresh: () => void;
  versions: Version[];
  replay: (d: Draft, later: boolean) => void;
}) {
  const [run, put] = useState<Run>(),
    [steps, update] = useState<Step[]>([]),
    [message, warn] = useState(""),
    [busy, lock] = useState(false),
    [saved, markSaved] = useState<number>(),
    [copied, copy] = useState(false);
  useEffect(() => {
    let stop = false,
      ws: WebSocket | undefined,
      retry: number,
      last = 0;
    function connect() {
      ws = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/runs/" +
          id +
          "/events?after=" +
          last,
      );
      ws.onmessage = (event) => {
        const { run, events } = JSON.parse(event.data);
        if (stop) return;
        put(run);
        update((a) => a.concat(events));
        last = events.at(-1)?.seq || last;
        if (!active(run)) {
          stop = true;
          refresh();
        }
      };
      ws.onclose = () => {
        if (!stop) retry = window.setTimeout(connect, 1100);
      };
    }
    connect();
    return () => {
      stop = true;
      clearTimeout(retry);
      ws?.close();
    };
  }, [id]);
  if (!run)
    return (
      <Overlay close={close} drawer>
        <h2>Run details</h2>
        <p>Loading events…</p>
      </Overlay>
    );
  const r = run,
    b = r.request.booking,
    current = versions.find((x) => x.site === r.site);
  async function change(approve?: boolean) {
    warn("");
    lock(true);
    try {
      if (approve === undefined) {
        const updated = await api("workflows/" + r.site + "/versions", {
          parent: r.version,
          run_id: id,
        });
        markSaved(updated.version);
      } else
        await api("runs/" + id + "/decision", {
          approve,
          token: r.token,
          booking: b,
          version: r.version,
        });
      refresh();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      lock(false);
    }
  }
  return (
    <Overlay close={close} drawer>
      <div className="heading">
        <Mark site={r.site} />
        <h2>{sites[r.site].name}</h2>
      </div>
      <div className="line">
        <Badge s={r.state} />
        <small>
          v{r.version} · {day(r.created)}, {clock(r.created)}
        </small>
      </div>
      <div className="trace">
        <code>{id}</code>
        <button
          aria-label="Copy trace ID"
          title="Copy trace ID"
          onClick={() =>
            navigator.clipboard.writeText(id).then(() => copy(true))
          }
        >
          {copied ? <Check size={15} /> : <Copy size={15} />}
        </button>
      </div>
      {b ? (
        <div className="bookingbox">
          <h3>
            {b.room} · {b.seats} seats
          </h3>
          <p>
            {b.date} at {b.time} · Simulation
          </p>
          {waiting(r) && (
            <>
              <p>Approve this exact request by {clock(r.expires!)}.</p>
              <div className="actions">
                <button disabled={busy} onClick={() => change(false)}>
                  Deny
                </button>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => change(true)}
                >
                  Approve booking
                </button>
              </div>
            </>
          )}
        </div>
      ) : (
        <p className="inputsummary">
          {desc(r)}
          {r.site === "lab" ? " · " + r.request.case : ""}
        </p>
      )}
      {active(r) && !waiting(r) && (
        <button
          disabled={busy}
          onClick={async () => {
            lock(true);
            try {
              await api("runs/" + id + "/cancel", {});
              refresh();
            } catch (e) {
              warn((e as Error).message);
            } finally {
              lock(false);
            }
          }}
        >
          Cancel run
        </button>
      )}
      {sites[r.site].kind === "Live" && !r.request.natural && !active(r) && (
        <div className="heading">
          {[false, true].map((later) => (
            <button
              key={String(later)}
              onClick={() =>
                replay(
                  {
                    site: r.site,
                    query: r.request.query,
                    limit: r.request.limit,
                  },
                  later,
                )
              }
            >
              {later ? <Clock3 size={15} /> : <RotateCcw size={15} />}
              {later ? "Schedule lookup" : "Run again"}
            </button>
          ))}
        </div>
      )}
      {r.error && (
        <div className="error">
          <AlertCircle size={16} />
          <div>
            <b>{r.error}</b>
            <p>
              {reasons[r.error] || "Check the last step and workflow inputs."}
            </p>
          </div>
        </div>
      )}
      {r.patch && (
        <div className="bookingbox">
          {r.patch.plan ? (
            <>
              <h3>Verified workflow</h3>
              <p>
                Rehearsed with <b>{r.patch.rehearsal?.query}</b> · limit{" "}
                {r.patch.rehearsal?.limit}
              </p>
              <ol className="compiled">
                {r.patch.plan.steps.map((s) => (
                  <li key={s.op}>
                    {s.op === "enter" ? "Press" : s.op} <code>{s.arg}</code>
                  </li>
                ))}
              </ol>
              {!saved && current?.version === r.version && (
                <small>
                  Saving makes this the default for future {sites[r.site].name}{" "}
                  runs in this workspace.
                </small>
              )}
            </>
          ) : (
            <>
              <h3>Verified selector repair</h3>
              <small>
                Method · {r.patch.method} · Checked in a fresh browser context
              </small>
              <p>
                − {r.patch.from}
                <br />+ {r.patch.to}
              </p>
            </>
          )}
          {saved ? (
            <p role="status">Saved as v{saved}</p>
          ) : current?.version === r.version ? (
            <button disabled={busy} onClick={() => change()}>
              Save as v{r.version + 1}
            </button>
          ) : (
            <small>Newer workflow version available</small>
          )}
        </div>
      )}
      {message && <p role="alert">{message}</p>}
      {r.result && (
        <section>
          <h3>
            Results <small>{r.result.length}</small>
          </h3>
          {r.result.length === 0 && <p>No results found.</p>}
          {r.result.map((x) =>
            x.url && r.site !== "lab" ? (
              <a key={x.url} href={x.url} rel="noreferrer" target="_blank">
                {x.name}
                <ExternalLink size={14} />
              </a>
            ) : (
              <p key={x.name}>{x.name}</p>
            ),
          )}
        </section>
      )}
      <section>
        <h3>Step timeline</h3>
        {steps.map((e) => (
          <div key={e.seq} className="step">
            <i />
            <span>{e.name.replaceAll("_", " ")}</span>
            <small>{e.ms != null ? e.ms + " ms" : clock(e.created)}</small>
          </div>
        ))}
      </section>
      <section>
        <h3>Telemetry</h3>
        {r.cloud_usage && (
          <p>
            {r.cloud_usage.model} ·{" "}
            {r.cloud_usage.http_status
              ? "HTTP " + r.cloud_usage.http_status
              : "No response"}
          </p>
        )}
        <div className="tele">
          {[
            ["Duration", seconds(duration(r))],
            ["Current attempt", r.attempt],
            ["Local calls", r.calls],
            ["Local tokens", r.tokens],
            ["Cloud calls", r.cloud_calls],
            [
              "Cloud tokens",
              r.cloud_usage?.totalTokenCount ?? (r.cloud_calls ? "—" : 0),
            ],
            [
              "Cloud time",
              r.cloud_usage ? r.cloud_usage.elapsed_ms + " ms" : "—",
            ],
            ["Reserved USD", "$" + r.cloud_reserved_usd.toFixed(3)],
          ].map(([k, v]) => (
            <div key={k}>
              {k}
              <b>{v}</b>
            </div>
          ))}
        </div>
      </section>
    </Overlay>
  );
}

function Command({ done }: { done: (id: string) => void }) {
  const [text, set] = useState(""),
    [error, warn] = useState(""),
    [busy, lock] = useState(false);
  const key = useRef(crypto.randomUUID());
  async function submit(e: FormEvent) {
    e.preventDefault();
    lock(true);
    warn("");
    try {
      const r = await api("runs", { prompt: text.trim() }, key.current);
      key.current = crypto.randomUUID();
      set("");
      done(r.id);
    } catch {
      warn(
        "Try “Show Python jobs” or a public GitHub, PyPI, train or Wikipedia lookup.",
      );
    } finally {
      lock(false);
    }
  }
  return (
    <>
      <form className="command" onSubmit={submit}>
        <Sparkles size={19} />
        <input
          aria-label="Natural language request"
          placeholder="Try “Find three Python repos about task queues”"
          maxLength={120}
          value={text}
          onChange={(e) => {
            set(e.target.value);
            warn("");
            key.current = crypto.randomUUID();
          }}
        />
        <button className="primary" disabled={busy || !text.trim()}>
          <Play size={14} />
          Run
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
type Draft = { site: Site; query: string; limit?: number };
function recordedLookup(): Draft | undefined {
  if (!location.hash.startsWith("#record?")) return;
  const params = new URLSearchParams(location.hash.slice(8));
  window.history.replaceState(null, "", location.pathname);
  const site = params.get("site") as Site,
    query = params.get("query");
  if (
    !["pypi", "github", "jobs", "wikipedia"].includes(site) ||
    !query ||
    query.length > 120 ||
    !/^[\p{L}\p{N} .+#:_\-]+$/u.test(query) ||
    /password|api.?key|access.?token|cookie|secret|bearer |gh[pousr]_|github_pat_|\bsk-|AKIA[A-Z0-9]{16}/i.test(
      query,
    )
  )
    return;
  return { site, query };
}
type Observation = {
  site: Site;
  runs: number;
  completed: number;
  failed: number;
  active: number;
  without_ai: number;
  replays: number;
  taught: number;
  average_seconds: number | null;
  local_tokens: number;
  cloud_tokens: number | null;
  reserved_usd: number;
  unmetered: number;
  repairs: number;
  local_calls: number;
  cloud_calls: number;
  queue_p95_seconds: number | null;
  p95_seconds: number | null;
};
type Delta = {
  id: string;
  prior_id: string;
  site: Site;
  query: string;
  finished: string;
  added: { name: string; url: string }[];
  removed: { name: string; url: string }[];
};
type Report = { sites: Observation[]; changes: Delta[] };

function Insights({ inspect }: { inspect: (id: string) => void }) {
  const [report, setReport] = useState<Report>();
  const [error, warn] = useState(false);
  useEffect(() => {
    let live = true;
    async function update() {
      try {
        const r = await api("insights");
        if (live) {
          setReport(r);
          warn(false);
        }
      } catch {
        if (live) warn(true);
      }
    }
    update();
    const timer = setInterval(update, 15000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, []);
  if (!report)
    return (
      <p role="status">
        {error ? "Could not load insights. Retrying…" : "Loading insights…"}
      </p>
    );
  const sum = (field: Exclude<keyof Observation, "site">) =>
    report.sites.reduce((n, r) => n + (r[field] ?? 0), 0);
  const completed = sum("completed");
  const avg =
    report.sites.reduce(
      (n, s) => n + s.completed * (s.average_seconds ?? 0),
      0,
    ) / completed;
  const measured = report.sites.flatMap((s) =>
    baseline
      .filter((b) => b.site === s.site)
      .map((b) => ({ runs: s.replays, tokens: b.tokens * s.replays })),
  );
  const eligible = measured.reduce((n, r) => n + r.runs, 0);
  const estimate = Math.round(measured.reduce((n, r) => n + r.tokens, 0));
  const total = sum("completed") + sum("failed");
  function p95(value: number | null) {
    return value === null ? "—" : value.toFixed(2) + "s";
  }
  return (
    <>
      {error && <p role="alert">Could not refresh. Showing the last report.</p>}
      <div className="stats">
        {[
          {
            name: "Public runs",
            value: sum("runs"),
            icon: Activity,
            color: "blue",
          },
          {
            name: "Completion",
            value: total
              ? Math.round((100 * sum("completed")) / total) + "%"
              : "—",
            icon: CheckCircle2,
            color: "mint",
          },
          {
            name: "Completed without AI",
            value: sum("without_ai"),
            icon: Blocks,
            color: "purple",
          },
          {
            name: "Verified repairs",
            value: sum("repairs"),
            icon: ShieldCheck,
            color: "amber",
          },
        ].map((s) => (
          <div key={s.name}>
            <span className={"statIcon " + s.color}>
              <s.icon size={19} />
            </span>
            <div>
              {s.name}
              <strong>{s.value}</strong>
            </div>
          </div>
        ))}
      </div>
      <section className="table usage">
        <h2>Inference and cost</h2>
        <dl>
          {[
            [
              "Completed without AI",
              completed
                ? Math.round((100 * sum("without_ai")) / completed) + "%"
                : "—",
            ],
            ["Avg. completed run", completed ? avg.toFixed(2) + " s" : "—"],
            [
              "Local calls / tokens",
              sum("local_calls") + " / " + sum("local_tokens"),
            ],
            [
              "Cloud calls / tokens",
              sum("cloud_calls") +
                " / " +
                sum("cloud_tokens") +
                (sum("unmetered") ? " + unknown" : ""),
            ],
            ["Cloud budget reserved", "$" + sum("reserved_usd").toFixed(2)],
            [
              "Est. planning tokens avoided",
              eligible ? "≈ " + estimate.toLocaleString() : "—",
            ],
          ].map(([name, v]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        <small>
          Past 14 days · {sum("taught")} verified teaching{" "}
          {sum("taught") === 1 ? "run" : "runs"}. Reserved budget can differ
          from actual charges.
        </small>
        <details>
          <summary>How the estimate works</summary>
          <p>
            We counted {eligible} eligible{" "}
            {eligible === 1 ? "replay" : "replays"} and applied the average Qwen
            2.5 3B planning cost for each site. Each average comes from two
            matched live searches. We exclude teaching, plain-English requests
            and sites without matching results.
          </p>
          {baseline.map((b) => (
            <p key={b.site}>
              {sites[b.site as Site].name} · {b.tokens} tokens per plan
            </p>
          ))}
        </details>
      </section>
      <div className="table">
        <div className="tablehead">
          <h2>Website performance</h2>
          <small>Past 14 days</small>
        </div>
        {report.sites.length ? (
          <>
            <div className="performance columns">
              <span>Website</span>
              <span>Completed</span>
              <span>Failed</span>
              <span>Queue p95</span>
              <span>Total p95</span>
              <span>AI calls</span>
            </div>
            {report.sites.map((r) => (
              <div className="performance" key={r.site}>
                <div className="heading">
                  <Mark site={r.site} />
                  <b>{sites[r.site].name}</b>
                </div>
                <span data-name="Completed">{r.completed}</span>
                <span data-name="Failed">{r.failed}</span>
                <span data-name="Queue p95">{p95(r.queue_p95_seconds)}</span>
                <span data-name="Total p95">{p95(r.p95_seconds)}</span>
                <span data-name="AI calls">
                  {r.local_calls + r.cloud_calls}
                </span>
              </div>
            ))}
          </>
        ) : (
          <div className="empty">
            <Activity />
            <b>No public runs yet</b>
            <p>Run a public lookup to start measuring.</p>
          </div>
        )}
      </div>
      <p className="caption">
        Completion counts completed and failed runs. Total time includes queue
        time for completed runs. Repairs are verified proposals, including those
        awaiting review.
      </p>
      <div className="table">
        <div className="tablehead">
          <h2>Result changes</h2>
          <small>Latest 30</small>
        </div>
        {report.changes.map((d) => (
          <article className="delta" key={d.id}>
            <div className="heading">
              <Mark site={d.site} />
              <div>
                <b>
                  {sites[d.site].name} · {d.query}
                </b>
                <p>
                  {day(d.finished)} · {clock(d.finished)}
                </p>
              </div>
            </div>
            {d.added.map((x) => (
              <a key={x.url} href={x.url} target="_blank" rel="noreferrer">
                + {x.name}
              </a>
            ))}
            {d.removed.map((x) => (
              <span key={x.url}>− {x.name}</span>
            ))}
            <div className="heading">
              <button className="link" onClick={() => inspect(d.prior_id)}>
                Previous run
              </button>
              <button className="link" onClick={() => inspect(d.id)}>
                Current run <ArrowRight size={13} />
              </button>
            </div>
          </article>
        ))}
        {!report.changes.length && (
          <div className="empty">
            <Inbox />
            <b>No changes recorded</b>
            <p>
              Schedule the same public lookup to track new results and version
              changes.
            </p>
          </div>
        )}
      </div>
      <p className="caption">
        Compares successful typed runs with matching inputs and result limits.
        Failed runs, natural language prompts and changes in order are excluded.
        A removed result may have moved outside the limit.
      </p>
    </>
  );
}

function App() {
  const [draft, setDraft] = useState<Draft | undefined>(recordedLookup);
  const [teach, setTeach] = useState(false);
  const [scheduleDraft, setScheduleDraft] = useState(false);
  function clearComposer() {
    setTeach(false);
    setDraft(undefined);
    compose(undefined);
    setScheduleDraft(false);
  }
  const [page, nav] = useState<Page>("Overview"),
    [schedules, setSchedules] = useState<Schedule[]>([]),
    [pair, setPair] = useState(false),
    [runs, setRuns] = useState<Run[]>([]),
    [versions, setVersions] = useState<Version[]>([]),
    [session, setup] = useState(""),
    [error, warn] = useState("");
  const [site, compose] = useState<Site>(),
    [id, inspect] = useState(""),
    [term, search] = useState(""),
    [filter, select] = useState(""),
    [menu, expand] = useState(false),
    [history, show] = useState<Site>(),
    [restore, confirm] = useState<number>();
  async function refresh() {
    try {
      const [r, v, s] = await Promise.all([
        api("runs"),
        api("workflows"),
        api("schedules"),
      ]);
      setSchedules(s);
      setRuns(r);
      setVersions(v);
      warn("");
    } catch {
      warn("Connection lost. Retrying…");
    }
  }
  useEffect(() => {
    let handler: number;
    async function init() {
      try {
        const u = await api("session");
        setup(u.workspace);
        if (draft) compose(draft.site);
        await refresh();
        handler = window.setInterval(refresh, 3500);
      } catch {
        warn("Waiting for the local service…");
        handler = window.setTimeout(init, 3000);
      }
    }
    init();
    return () => clearInterval(handler);
  }, []);
  function go(page: Page) {
    nav(page);
    expand(false);
    search("");
    select("");
  }
  const live = runs.filter((r) => sites[r.site].kind === "Live");
  const approved = runs.filter(waiting);
  const list = (
    page === "Approvals" ? approved : page === "Overview" ? live : runs
  ).filter(
    (r) =>
      (!filter || r.state === filter) &&
      [sites[r.site].name, desc(r), r.id]
        .join(" ")
        .toLowerCase()
        .includes(term.toLowerCase()),
  );
  const success = live.filter((r) => r.state === "completed");
  const durations = success
    .map(duration)
    .filter((n): n is number => n !== null)
    .sort((a, b) => a - b);
  const n = durations.length,
    median = n ? (durations[n >> 1] + durations[(n - 1) >> 1]) / 2 : null;
  const finished = live.filter((r) =>
    ["completed", "failed", "needs_review"].includes(r.state),
  ).length;
  const overview = page === "Overview",
    historyRows = versions.filter((v) => v.site === history);
  const stats = [
    { label: "Live runs", icon: Activity, value: live.length, color: "mint" },
    {
      label: "Success rate",
      icon: CheckCircle2,
      value: finished
        ? Math.round((100 * success.length) / finished) + "%"
        : "—",
      color: "blue",
    },
    {
      label: "Median duration",
      icon: Timer,
      value: seconds(median),
      color: "purple",
    },
    {
      label: "Live sites used",
      icon: Clock3,
      value: new Set(live.map((r) => r.site)).size,
      color: "amber",
    },
  ];
  return (
    <div className="app">
      {menu && <div className="shade" onClick={() => expand(false)} />}
      <aside className={menu ? "expanded" : ""}>
        <div className="brand">
          <svg
            width="32"
            height="32"
            viewBox="0 0 32 32"
            fill="none"
            strokeWidth="2.9"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path stroke="#88e6c7" d="M9 4H3v24h6M23 4h6v24h-6" />
            <path stroke="white" d="M9 16l5 5 9-10" />
          </svg>
          Domproof
        </div>
        <div className="group">Workspace</div>
        {(Object.keys(pages) as Page[]).map((p) => {
          const Icon = pages[p];
          return (
            <button
              key={p}
              className={p === page ? "selected" : ""}
              onClick={() => go(p)}
            >
              <Icon size={18} />
              {p}
              {p === "Approvals" && approved.length > 0 && (
                <b>{approved.length}</b>
              )}
            </button>
          );
        })}
        <div className="sidebottom">
          <a href="/tour/" className="tour" target="_blank" rel="noreferrer">
            Product tour <ArrowUpRight size={15} />
          </a>
          <div className="profile">
            <span>DP</span>
            <div>
              Local workspace<small>{session || "Connecting…"}</small>
            </div>
          </div>
        </div>
      </aside>
      <main>
        <header>
          <button aria-label="Menu" onClick={() => expand(true)}>
            <Menu />
          </button>
          <Blocks size={16} />
          Workspace <ChevronRight size={14} />
          <b>{page}</b>
          <span className={session && !error ? "online" : "offline"}>
            <i />
            {session && !error ? "API connected" : "Connecting"}
          </span>
        </header>
        <div className="body">
          <div className="title">
            <div>
              <h1>{page}</h1>
              <p>
                {
                  {
                    Overview:
                      "Results from live websites only. See Runs for all activity.",
                    Workflows:
                      "Start a workflow or inspect its version history.",
                    Schedules:
                      "Manage upcoming and recurring reads. Times are shown in your local time zone.",
                    Insights:
                      "Public workflow results and performance over the last 14 days.",
                    Runs: "Search the latest 100 runs and inspect their traces.",
                    Approvals:
                      "Review pending requests before they can be submitted.",
                  }[page]
                }
              </p>
            </div>
            <div className="runButtons">
              {(overview || page === "Workflows") && (
                <button
                  disabled={!session}
                  onClick={() => {
                    setTeach(true);
                    compose("github");
                  }}
                >
                  Teach workflow
                </button>
              )}
              <button
                className="primary"
                onClick={() => compose("github")}
                disabled={!session}
              >
                <Plus size={18} />
                {page === "Schedules" ? "New schedule" : "New run"}
              </button>
            </div>
          </div>
          {error && <p role="alert">{error}</p>}
          {overview && (
            <Command
              done={(rid) => {
                inspect(rid);
                refresh();
              }}
            />
          )}
          {overview && (
            <div className="stats">
              {stats.map((s) => (
                <div key={s.label}>
                  <span className={"statIcon " + s.color}>
                    <s.icon size={19} />
                  </span>
                  <div>
                    {s.label}
                    <strong>{s.value}</strong>
                  </div>
                </div>
              ))}
            </div>
          )}
          {(overview || page === "Workflows") && (
            <>
              {overview && (
                <div className="sectionhead">
                  <h2>Quick start</h2>
                  <button className="link" onClick={() => go("Workflows")}>
                    All workflows <ArrowRight size={15} />
                  </button>
                </div>
              )}
              <div className="cards">
                {(Object.keys(sites) as Site[])
                  .slice(0, overview ? 3 : undefined)
                  .map((k) => (
                    <div className="card" key={k}>
                      <button className="cardBody" onClick={() => compose(k)}>
                        <span className="pair">
                          <Mark site={k} />
                          <span className="type">{sites[k].kind}</span>
                          <span className="cardarrow">
                            <ArrowUpRight size={17} />
                          </span>
                        </span>
                        <b>{sites[k].name}</b>
                        <span>{sites[k].desc}</span>
                      </button>
                      {!overview && (
                        <button
                          className="version"
                          onClick={() => {
                            show(k);
                            confirm(undefined);
                          }}
                        >
                          <GitBranch size={14} /> v
                          {versions.find((v) => v.site === k)?.version} ·
                          Version history <ChevronRight size={14} />
                        </button>
                      )}
                    </div>
                  ))}
              </div>
            </>
          )}
          {page === "Workflows" && (
            <div className="actions">
              <button onClick={() => setPair(true)}>
                <Blocks size={16} />
                Connect MCP client
              </button>
            </div>
          )}
          {page === "Insights" && <Insights inspect={inspect} />}
          {page === "Schedules" && (
            <div className="table">
              <div className="tablehead">
                <h2>Upcoming runs</h2>
                <small>{schedules.length} active</small>
              </div>
              {schedules.map((s) => (
                <div className="scheduleRow" key={s.id}>
                  <Mark site={s.spec.request.site} />
                  <div>
                    <b>{sites[s.spec.request.site].name}</b>
                    <p>{s.spec.request.query || "Synthetic schedule"}</p>
                  </div>
                  <div>
                    <b>
                      {day(s.next_at)} · {clock(s.next_at)}
                    </b>
                    <p>
                      {s.spec.every_minutes
                        ? {
                            60: "Hourly",
                            1440: "Every 24 hours",
                            10080: "Every 7 days",
                          }[s.spec.every_minutes] ||
                          "Every " + s.spec.every_minutes + " minutes"
                        : "Once"}
                    </p>
                  </div>
                  <div className="pair">
                    {s.last_run && (
                      <button
                        className="link"
                        onClick={() => inspect(s.last_run!)}
                      >
                        Last run
                      </button>
                    )}
                    <button
                      onClick={async () => {
                        try {
                          await api("schedules/" + s.id + "/cancel", {});
                          refresh();
                        } catch (e) {
                          alert((e as Error).message);
                        }
                      }}
                    >
                      Cancel schedule
                    </button>
                  </div>
                </div>
              ))}
              {!schedules.length && (
                <div className="empty">
                  <span>
                    <Clock3 size={24} />
                  </span>
                  <b>No upcoming runs</b>
                  <p>
                    Schedule a read once or repeat it hourly, daily or weekly.
                  </p>
                </div>
              )}
            </div>
          )}
          {page !== "Workflows" &&
            page !== "Schedules" &&
            page !== "Insights" && (
              <div className="table">
                <div className="tablehead">
                  <h2>
                    {overview
                      ? "Recent runs"
                      : page === "Approvals"
                        ? "Awaiting review"
                        : "Run history"}
                  </h2>
                  {overview ? (
                    <button className="link" onClick={() => go("Runs")}>
                      View all <ArrowRight size={15} />
                    </button>
                  ) : (
                    page === "Runs" && (
                      <div className="filters">
                        <label>
                          <Search size={15} />
                          <input
                            aria-label="Search runs"
                            placeholder="Search runs"
                            value={term}
                            onChange={(e) => search(e.target.value)}
                          />
                        </label>
                        <label>
                          <ListFilter size={15} />
                          <select
                            aria-label="Filter status"
                            value={filter}
                            onChange={(e) => select(e.target.value)}
                          >
                            <option value="">All statuses</option>
                            {Object.entries(labels).map(([k, v]) => (
                              <option key={k} value={k}>
                                {v}
                              </option>
                            ))}
                          </select>
                        </label>
                      </div>
                    )
                  )}
                </div>
                <div className="row cols">
                  <span>Workflow</span>
                  <span>Status</span>
                  <span>Duration</span>
                  <span>Created</span>
                  <span />
                </div>
                {list.slice(0, overview ? 6 : 100).map((r) => (
                  <button
                    key={r.id}
                    className="row"
                    onClick={() => inspect(r.id)}
                  >
                    <span className="runName">
                      <Mark site={r.site} />
                      <span>
                        <b>{sites[r.site].name}</b>
                        <small>{desc(r)}</small>
                      </span>
                    </span>
                    <span>
                      <Badge s={r.state} />
                    </span>
                    <span>{seconds(duration(r))}</span>
                    <span>
                      {day(r.created)}, {clock(r.created)}
                    </span>
                    <ChevronRight size={16} />
                  </button>
                ))}
                {!list.length && (
                  <div className="empty">
                    <span>
                      {page === "Approvals" ? <ShieldCheck /> : <Inbox />}
                    </span>
                    <b>
                      {!session
                        ? "Loading runs…"
                        : page === "Approvals"
                          ? "No requests to review"
                          : term || filter
                            ? "No matching runs"
                            : "No runs yet"}
                    </b>
                    <p>
                      {page === "Approvals"
                        ? "New booking requests will appear here."
                        : term || filter
                          ? "Change the search or status filter."
                          : "Start a workflow to see results and step timings here."}
                    </p>
                  </div>
                )}
              </div>
            )}
        </div>
      </main>
      {pair && <PairClient close={() => setPair(false)} />}
      {site && (
        <Composer
          teach={teach}
          draft={draft}
          recurring={draft ? scheduleDraft : page === "Schedules"}
          schedule={() => {
            clearComposer();
            go("Schedules");
            refresh();
          }}
          initial={site}
          close={clearComposer}
          done={(rid) => {
            clearComposer();
            inspect(rid);
            refresh();
          }}
        />
      )}
      {id && (
        <Inspector
          id={id}
          close={() => {
            inspect("");
            refresh();
          }}
          refresh={refresh}
          versions={versions}
          replay={(input, later) => {
            inspect("");
            setDraft(input);
            setScheduleDraft(later);
            compose(input.site);
          }}
        />
      )}
      {history && (
        <Overlay close={() => show(undefined)}>
          <h2>Version history</h2>
          <p>{sites[history].name}</p>
          {historyRows.map((v, i) => (
            <div key={v.version} className="historic">
              <div>
                <b>
                  v{v.version} · {v.reason}
                </b>
                <p>{v.label}</p>
              </div>
              {!i ? (
                <small>Current</small>
              ) : (
                <button onClick={() => confirm(v.version)}>
                  <RotateCcw size={14} />
                  Restore
                </button>
              )}
            </div>
          ))}
          {restore && (
            <div className="actions">
              <button onClick={() => confirm(undefined)}>Cancel</button>
              <button
                className="primary"
                onClick={async () => {
                  try {
                    await api("workflows/" + history + "/versions", {
                      parent: historyRows[0].version,
                      version: restore,
                    });
                    show(undefined);
                    refresh();
                  } catch {
                    show(undefined);
                    alert("Version changed. Check the latest history.");
                  }
                }}
              >
                Restore v{restore} as a new version
              </button>
            </div>
          )}
        </Overlay>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
