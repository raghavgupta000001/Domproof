import { capture, origin, reviewURL, supported } from "./capture.mjs";
const el = (id) => document.getElementById(id);
const button = (parent, name, act, style = "") => {
  const b = document.createElement("button");
  b.textContent = name;
  b.className = style;
  b.onclick = async () => {
    b.disabled = true;
    try {
      await act();
    } catch {
      el("status").textContent =
        "Unable to save the lookup. Reopen the panel and try again.";
    } finally {
      b.disabled = false;
    }
  };
  parent.append(b);
};
async function review(entry) {
  await chrome.tabs.create({ url: reviewURL(entry) });
}
async function render() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const host = origin(tab.url);
  const draft = capture(tab.url);
  const { recording } = await chrome.storage.session.get("recording");
  const { saved = [] } = await chrome.storage.local.get("saved");
  const controls = el("controls"),
    library = el("saved");
  controls.replaceChildren();
  library.replaceChildren();
  const valid =
    !recording || (recording.tab === tab.id && recording.host === host);
  el("title").textContent = recording
    ? "Recording a lookup"
    : "Record a lookup";
  el("preview").hidden = true;
  el("status").textContent = !valid
    ? "Return to the same tab and website, or cancel this recording."
    : !host
      ? "Open GitHub, PyPI, the Python Job Board or English Wikipedia."
      : draft
        ? "Review this public lookup before saving it. You can edit the input in Domproof."
        : "Open a package, job board or public search results in this tab, then reopen this panel.";
  async function stop() {
    await chrome.storage.session.remove("recording");
    await chrome.action.setBadgeText({ text: "" });
  }
  if (valid && draft) {
    el("preview").hidden = false;
    el("site").textContent = supported[host];
    el("query").textContent = draft.query;
    button(
      controls,
      recording ? "Finish and review" : "Save and review",
      async () => {
        const entries = saved.filter(
          (x) => x.site !== draft.site || x.query !== draft.query,
        );
        if (entries.length >= 30) {
          el("status").textContent =
            "Remove a saved lookup first. The limit is 30.";
          return;
        }
        await chrome.storage.local.set({ saved: [draft, ...entries] });
        await stop();
        await review(draft);
      },
      "primary",
    );
  } else if (host && !recording) {
    button(
      controls,
      "Start recording",
      async () => {
        await chrome.storage.session.set({ recording: { tab: tab.id, host } });
        await chrome.action.setBadgeText({ text: "REC" });
        window.close();
      },
      "primary",
    );
  }
  if (recording)
    button(controls, "Cancel", async () => {
      await stop();
      await render();
    });
  if (!saved.length) library.textContent = "No saved lookups yet.";
  for (const entry of saved) {
    const row = document.createElement("div");
    row.className = "row";
    button(row, entry.site + " · " + entry.query, () => review(entry));
    button(row, "Remove", async () => {
      await chrome.storage.local.set({
        saved: saved.filter((x) => x !== entry),
      });
      await render();
    });
    library.append(row);
  }
}
await render();
