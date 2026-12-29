import assert from "node:assert/strict";
import test from "node:test";
import { capture, reviewURL } from "../extension/capture.mjs";
test("only a typed lookup survives capture", () => {
  const lookup = capture(
    "https://github.com/search?q=C%2B%2B&type=repositories&tracking=private#secret",
  );
  assert.deepEqual(lookup, { site: "github", query: "C++" });
  assert.equal(
    reviewURL(lookup),
    "http://127.0.0.1:8097/#record?site=github&query=C%2B%2B",
  );
  assert.equal(capture("https://pypi.org/project/fastapi/").query, "fastapi");
  assert.equal(capture("https://www.python.org/jobs/").query, "latest");
  assert.equal(
    capture(
      "https://en.wikipedia.org/w/index.php?title=Special:Search&search=Trains",
    ).query,
    "Trains",
  );
});
test("unsupported or unsafe addresses have no draft", () => {
  for (const url of [
    "chrome://settings",
    "https://github.com.evil.test/search?type=repositories&q=abc",
    "https://a@pypi.org/project/test/",
    "http://pypi.org/project/test/",
    "https://pypi.org/project/requests/1.0/",
    "https://github.com/search?q=abc&type=users",
    "https://github.com/search?q=ghp_123&type=repositories",
    "https://github.com/search?q=foo&q=bar&type=repositories",
    "https://github.com/search?q=a%40example.com&type=repositories",
    "https://www.python.org/jobs/?page=2",
  ])
    assert.equal(capture(url), null, url);
});

import {
  lookupURL,
  compare,
  read,
  watchOrigin,
} from "../extension/capture.mjs";
import { validatedDraft } from "../extension/assist.mjs";
test("standalone replay is limited to verified public lookup URLs", () => {
  for (const [site, query] of [
    ["github", "playwright language:Python"],
    ["jobs", "latest"],
    ["pypi", "requests"],
    ["wikipedia", "C++"],
  ]) {
    assert.deepEqual(capture(lookupURL({ site, query })), { site, query });
  }
  for (const candidate of [
    { site: "github", query: "secret password" },
    { site: "pypi", query: "../login" },
    { site: "jobs", query: "pay" },
    { site: "evil", query: "latest" },
    { site: "jobs", query: "latest", action: "click" },
  ]) {
    assert.throws(() => validatedDraft(candidate));
  }
  assert.throws(() => watchOrigin("jobs"));
});
test("a watch ignores ranking changes and tracks additions and removals", () => {
  assert.deepEqual(compare(undefined, ["a"]), []);
  assert.deepEqual(compare(["a", "b"], ["b", "a"]), []);
  assert.deepEqual(compare(["a", "b"], ["b", "c"]), ["+ c", "− a"]);
});
test("scheduled reads omit cookies and reject mismatched package names", async (t) => {
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "https://pypi.org/pypi/fastapi/json");
    assert.equal(options.credentials, "omit");
    assert.equal(options.redirect, "error");
    return Response.json({ info: { name: "other", version: "1" } });
  });
  await assert.rejects(read({ site: "pypi", query: "fastapi" }), /mismatch/);
});
