// Accept only URLs that can be reduced to a typed, read-only Domproof request.
export const supported = {
  "https://github.com": "GitHub repositories",
  "https://pypi.org": "PyPI package",
  "https://www.python.org": "Python Job Board",
  "https://en.wikipedia.org": "Wikipedia search",
};
export function origin(url) {
  try {
    const u = new URL(url);
    if (!u.username && !u.password && Object.hasOwn(supported, u.origin))
      return u.origin;
  } catch {}
  return null;
}
export function capture(url) {
  const host = origin(url);
  if (!host) return null;
  const { pathname, searchParams: params } = new URL(url);
  let site, query;
  const one = (key) =>
    params.getAll(key).length === 1 ? params.get(key) : null;
  if (
    host === "https://github.com" &&
    pathname === "/search" &&
    one("type")?.toLowerCase() === "repositories"
  ) {
    site = "github";
    query = one("q");
  } else if (host === "https://pypi.org") {
    site = "pypi";
    query = pathname.match(/^\/project\/([\w.-]+)\/?$/)?.[1];
  } else if (
    host === "https://www.python.org" &&
    pathname === "/jobs/" &&
    !params.size
  ) {
    site = "jobs";
    query = "latest";
  } else if (
    host === "https://en.wikipedia.org" &&
    pathname === "/w/index.php" &&
    one("title") === "Special:Search"
  ) {
    site = "wikipedia";
    query = one("search");
  }
  if (
    !query ||
    query.length > 120 ||
    !/^[\p{L}\p{N} .+#:_\-]+$/u.test(query) ||
    !/[\p{L}\p{N}]/u.test(query) ||
    query !== query.trim() ||
    query.includes("  ") ||
    /password|api.?key|access.?token|cookie|secret|bearer |gh[pousr]_|github_pat_|\bsk-|AKIA[A-Z0-9]{16}|https?:/i.test(
      query,
    )
  )
    return null;
  return { site, query };
}
export function reviewURL({ site, query }) {
  return (
    "http://127.0.0.1:8097/#record?" + new URLSearchParams({ site, query })
  );
}

export function lookupURL({ site, query }) {
  if (typeof query !== "string" || !query.trim())
    throw Error("Enter a public lookup.");
  const q = encodeURIComponent(query);
  const url = {
    jobs: "https://www.python.org/jobs/",
    github: "https://github.com/search?type=repositories&q=" + q,
    pypi: "https://pypi.org/project/" + q + "/",
    wikipedia:
      "https://en.wikipedia.org/w/index.php?title=Special:Search&fulltext=1&search=" +
      q,
  }[site];
  const parsed = capture(url);
  if (
    !parsed ||
    parsed.site !== site ||
    parsed.query !== query ||
    (site === "pypi" &&
      !/^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$/.test(query))
  )
    throw Error("Use a supported, public search term.");
  return url;
}
export function watchKey(entry) {
  return "watch:" + lookupURL(entry);
}
export function watchOrigin(site) {
  if (site === "pypi") return "https://pypi.org/*";
  if (site === "github") return "https://api.github.com/*";
  throw Error("Monitoring is available for GitHub and PyPI.");
}
export async function read(entry) {
  lookupURL(entry);
  const { site, query } = entry;
  watchOrigin(site);
  const url =
    site === "pypi"
      ? "https://pypi.org/pypi/" + encodeURIComponent(query) + "/json"
      : "https://api.github.com/search/repositories?per_page=5&q=" +
        encodeURIComponent(query + " is:public");
  const res = await fetch(url, {
    credentials: "omit",
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.timeout(15000),
  });
  if (!res.ok) throw Error("HTTP " + res.status);
  const data = await res.json();
  if (site === "pypi") {
    const normalize = (x) => x.toLowerCase().replace(/[._-]+/g, "-");
    if (normalize(data.info.name) !== normalize(query) || !data.info.version)
      throw Error("Package mismatch");
    return [data.info.name + " " + data.info.version];
  }
  if (!Array.isArray(data.items) || data.incomplete_results)
    throw Error("Incomplete search");
  return data.items.slice(0, 5).map((repo) => {
    if (
      repo.private !== false ||
      repo.html_url !== "https://github.com/" + repo.full_name
    )
      throw Error("Unverified repository");
    return repo.full_name;
  });
}
export function compare(previous, current) {
  if (!previous) return [];
  return [
    ...current.filter((x) => !previous.includes(x)).map((x) => "+ " + x),
    ...previous.filter((x) => !current.includes(x)).map((x) => "− " + x),
  ];
}
