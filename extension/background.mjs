import { compare, read, watchKey, watchOrigin } from "./capture.mjs";
const interval = 1440;
async function restore() {
  const all = await chrome.storage.local.get(null);
  for (const [name, record] of Object.entries(all)) {
    if (
      name.startsWith("watch:") &&
      record.daily &&
      !(await chrome.alarms.get(name))
    )
      await chrome.alarms.create(name, {
        when: Math.max(Date.now() + 60000, record.time + 86400000),
        periodInMinutes: interval,
      });
  }
}
chrome.runtime.onInstalled.addListener(restore);
chrome.runtime.onStartup.addListener(restore);
async function check(entry, daily) {
  const name = watchKey(entry);
  if (
    !(await chrome.permissions.contains({ origins: [watchOrigin(entry.site)] }))
  )
    throw Error("Grant permission to read this public website.");
  const previous = (await chrome.storage.local.get(name))[name];
  const current = await read(entry);
  const changes = compare(previous?.current, current);
  if (
    !(await chrome.storage.local.get({ saved: [] })).saved.some(
      (e) => watchKey(e) === name,
    )
  )
    return;
  const record = {
    entry,
    time: Date.now(),
    current,
    changes,
    daily: daily ?? previous?.daily ?? false,
  };
  if (
    daily === undefined &&
    !(await chrome.storage.local.get(name))[name]?.daily
  )
    return;
  await chrome.storage.local.set({ [name]: record });
  if (daily === true)
    await chrome.alarms.create(name, { periodInMinutes: interval });
  if (changes.length) await chrome.action.setBadgeText({ text: "NEW" });
}
chrome.alarms.onAlarm.addListener(async ({ name }) => {
  const record = (await chrome.storage.local.get(name))[name];
  if (!record?.daily) return chrome.alarms.clear(name);
  try {
    await check(record.entry);
  } catch (e) {
    if ((await chrome.storage.local.get(name))[name]?.daily) {
      await chrome.storage.local.set({
        [name]: { ...record, error: String(e.message), daily: false },
      });
      await chrome.alarms.clear(name);
      await chrome.action.setBadgeText({ text: "!" });
    }
  }
});
chrome.runtime.onMessage.addListener((msg, sender, respond) => {
  if (sender.id !== chrome.runtime.id || msg.action !== "check") return;
  check(msg.entry, Boolean(msg.daily))
    .then(() => respond({ ok: true }))
    .catch((e) => respond({ error: e.message }));
  return true;
});
