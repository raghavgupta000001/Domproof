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
