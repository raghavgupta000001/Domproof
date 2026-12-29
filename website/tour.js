const steps = [
  "Chrome reduces a supported page address to a workflow and a public input. The dashboard waits for you to review the input before it submits a request.",
  "FastAPI stores the run and its workflow version in PostgreSQL. Redis Streams delivers the run ID to a worker. A lease prevents a stale worker from recording a result.",
  "Playwright opens a fresh browser context. The worker visits a fixed public destination and follows the saved workflow. It checks the destination before reading results.",
  "If a known selector changes, the worker can propose a replacement. It repeats the lookup in a new context before offering the repair for your approval. Each saved revision can be rolled back.",
];
function selectOne(group, index) {
  group
    .querySelectorAll("button")
    .forEach((b, i) => b.setAttribute("aria-pressed", String(i === index)));
}
const pipeline = document.querySelector(".pipeline");
pipeline.querySelectorAll("button").forEach(
  (b, i) =>
    (b.onclick = () => {
      selectOne(pipeline, i);
      document.getElementById("explain").textContent = steps[i];
    }),
);
pipeline.firstElementChild.click();
const group = document.getElementById("runs");
window.records.forEach((r, i) => {
  const button = document.createElement("button");
  button.textContent = ["Job board", "PyPI", "Recheck"][i];
  group.append(button);
  button.onclick = () => {
    selectOne(group, i);
    const detail = document.getElementById("detail");
    const label = document.createElement("small"),
      result = document.createElement("b"),
      timing = document.createElement("div");
    timing.className = "timing";
    label.textContent =
      (r.site === "jobs" ? "Python.org" : "PyPI") + " / " + r.request.query;
    result.textContent = r.result[0].name;
    const values = [
      r.state,
      ((Date.parse(r.finished) - Date.parse(r.created)) / 1000).toFixed(2) +
        " seconds",
      r.calls + r.cloud_calls + " model calls",
    ];
    for (const value of values) {
      const field = document.createElement("span");
      field.textContent = value;
      timing.append(field);
    }
    detail.replaceChildren(label, result, timing);
  };
});
group.firstElementChild.click();
