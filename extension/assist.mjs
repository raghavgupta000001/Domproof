import { lookupURL } from "./capture.mjs";

export function validatedDraft(data) {
  if (
    !data ||
    typeof data.site !== "string" ||
    typeof data.query !== "string" ||
    Object.keys(data).sort().join() !== "query,site"
  )
    throw Error("No supported lookup was returned.");
  lookupURL(data);
  return data;
}
export async function draft({ provider, model, prompt, key }) {
  if (
    !prompt ||
    prompt.length > 160 ||
    /[\r\n@]|https?:|password|token|api.?key|secret|gh[pousr]_|bearer|AIza/i.test(
      prompt,
    )
  )
    throw Error("Describe a public search without credentials or links.");
  const cloud = provider === "gemini";
  if (
    !cloud &&
    (!/^[\w.:/-]+$/.test(model) || model.toLowerCase().includes("cloud"))
  )
    throw Error("Choose a local Ollama model.");
  const origin = cloud
    ? "https://generativelanguage.googleapis.com"
    : "http://127.0.0.1";
  if (!(await chrome.permissions.request({ origins: [origin + "/*"] })))
    throw Error("Provider permission declined.");
  const instruction =
    'Return only JSON {"site":"github","query":"topic"}. Allowed sites: github for repository searches, pypi for package names, wikipedia for article searches, jobs for the Python Job Board (query must be latest). Return {} for unsupported actions. Public request: ' +
    prompt;
  const headers = { "Content-Type": "application/json" };
  if (cloud) {
    const secret = key || (await chrome.storage.session.get("gemini")).gemini;
    if (!secret) throw Error("Enter your Gemini key.");
    headers["x-goog-api-key"] = secret;
  }
  const response = await fetch(
    cloud
      ? origin + "/v1beta/models/gemini-helium:generateContent"
      : origin + ":11434/api/chat",
    {
      method: "POST",
      credentials: "omit",
      redirect: "error",
      signal: AbortSignal.timeout(65000),
      headers,
      body: JSON.stringify(
        cloud
          ? {
              contents: [{ parts: [{ text: instruction }] }],
              generationConfig: {
                thinkingConfig: { thinkingLevel: "MINIMAL" },
                maxOutputTokens: 256,
                responseMimeType: "application/json",
              },
            }
          : {
              model,
              stream: false,
              format: "json",
              messages: [{ role: "user", content: instruction }],
            },
      ),
    },
  );
  if (!response.ok) throw Error("Provider returned HTTP " + response.status);
  const data = await response.json();
  const text = cloud
    ? data.candidates?.[0]?.content?.parts?.find((p) => !p.thought)?.text
    : data.message?.content;
  if (cloud && key) await chrome.storage.session.set({ gemini: key });
  let parsed;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw Error("Provider returned an invalid draft.");
  }
  return validatedDraft(parsed);
}
