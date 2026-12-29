import { draft } from "./assist.mjs";
import {
  capture,
  origin,
  reviewURL,
  supported,
  lookupURL,
  watchKey,
  watchOrigin,
} from "./capture.mjs";
const el = (id) => document.getElementById(id);
const button = (parent, name, act, style = "") => {
  const b = document.createElement("button");
  b.textContent = name;
  b.className = style;
  b.onclick = async () => {
    b.disabled = true;
    try {
      await act();
    } catch (e) {
      el("notice").textContent = e.message;
    } finally {
      b.disabled = false;
    }
  };
  parent.append(b);
};
async function review(entry) {
  lookupURL(entry);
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
    button(controls, "Save", async () => {
      await save(draft);
      await stop();
      await render();
    });
    el("preview").hidden = false;
    el("site").textContent = supported[host];
    el("query").textContent = draft.query;
    button(
      controls,
      recording ? "Finish and review" : "Save and review",
      async () => {
        await save(draft);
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
    let name;
    try {
      name = watchKey(entry);
    } catch {
      continue;
    }
    const card = document.createElement("section");
    const heading = document.createElement("b");
    heading.textContent = entry.site + " · " + entry.query;
    card.append(heading);
    const row = document.createElement("div");
    row.className = "row";
    button(
      row,
      "Open",
      () => chrome.tabs.create({ url: lookupURL(entry) }),
      "primary",
    );
    button(row, "Review", () => review(entry));
    button(row, "Remove", async () => {
      await chrome.alarms.clear(name);
      await chrome.storage.local.remove(name);
      await chrome.storage.local.set({
        saved: saved.filter((x) => x !== entry),
      });
      await render();
    });
    card.append(row);
    if (["github", "pypi"].includes(entry.site)) {
      const record = (await chrome.storage.local.get(name))[name];
      const actions = document.createElement("div");
      actions.className = "row";
      const check = async (daily) => {
        if (
          !(await chrome.permissions.request({
            origins: [watchOrigin(entry.site)],
          }))
        )
          throw Error("Read permission declined.");
        const result = await chrome.runtime.sendMessage({
          action: "check",
          entry,
          daily,
        });
        if (result.error) throw Error(result.error);
        await render();
      };
      button(actions, "Check now", () => check(record?.daily));
      button(
        actions,
        record?.daily ? "Stop daily checks" : "Watch daily",
        async () => {
          if (!record?.daily) return check(true);
          await chrome.alarms.clear(name);
          await chrome.storage.local.set({
            [name]: { ...record, daily: false },
          });
          await render();
        },
      );
      card.append(actions);
      if (record) {
        const report = document.createElement("p");
        report.textContent = [
          record.error
            ? "Paused · " + record.error
            : "Last check · " + new Date(record.time).toLocaleString(),
          ...(record.changes.length
            ? record.changes
            : record.current.length
              ? record.current
              : ["No results"]),
        ].join("\n");
        card.append(report);
      }
    }
    library.append(card);
  }
  if (!recording) await chrome.action.setBadgeText({ text: "" });
}

async function save(entry) {
  lookupURL(entry);
  const { saved = [] } = await chrome.storage.local.get("saved");
  const entries = saved.filter(
    (x) => x.site !== entry.site || x.query !== entry.query,
  );
  if (entries.length >= 30)
    throw Error("Remove a saved lookup first. The limit is 30.");
  await chrome.storage.local.set({ saved: [entry, ...entries] });
  el("notice").textContent = "Saved on this device.";
}
el("panel").hidden = location.search === "?panel";
if (!el("panel").hidden) {
  el("panel").disabled = true;
  const current = await chrome.windows.getCurrent();
  el("panel").onclick = () =>
    chrome.sidePanel.open({ windowId: current.id }).catch(() => {
      el("notice").textContent = "Open Domproof from Chrome’s side panel menu.";
    });
  el("panel").disabled = false;
}
el("target").onchange = () => {
  el("term").readOnly = el("target").value === "jobs";
  el("term").value = el("term").readOnly ? "latest" : "";
};
el("manual").onsubmit = async (event) => {
  event.preventDefault();
  try {
    await save({ site: el("target").value, query: el("term").value.trim() });
    await render();
    el("create").open = false;
  } catch (e) {
    el("notice").textContent = e.message;
  }
};
el("forget").onclick = async () => {
  await chrome.storage.session.remove("gemini");
  el("key").value = "";
  el("notice").textContent = "Session key cleared.";
};
el("draft").onclick = async () => {
  const provider = el("provider").value;
  const key = el("key").value.trim();
  el("draft").disabled = true;
  el("notice").textContent = "Preparing a draft…";
  try {
    const entry = await draft({
      provider,
      key,
      model: el("model").value,
      prompt: el("prompt").value.trim(),
    });
    el("target").value = entry.site;
    el("target").onchange();
    el("term").value = entry.query;
    el("key").value = "";
    el("notice").textContent = "Review the suggestion before saving.";
  } catch (e) {
    el("notice").textContent = e.message;
    if (provider === "auto") {
      el("provider").value = "gemini";
      el("notice").textContent +=
        " Select Draft lookup again to allow one Gemini call.";
    }
  } finally {
    el("draft").disabled = false;
  }
};
if (el("panel").hidden) chrome.tabs.onActivated.addListener(() => render());
await render();
