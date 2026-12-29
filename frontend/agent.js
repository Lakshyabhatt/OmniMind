export const modes = {
  auto: ["Auto", "Ask about your PDFs, search the web or calculate…"],
  pdf: ["PDFs", "Ask a question about your uploaded PDFs…"],
  web: ["Web", "Search the web for a topic…"],
  calc: ["Calculator", "Enter a calculation, e.g. 25% of 48500…"],
};
export function requestFor(text, mode, session, memory, hasDocs) {
  let question = text.trim();
  if (!question) throw Error("Enter a question.");
  if (mode !== "auto") {
    if (
      question.includes("|") ||
      (question.startsWith("/") &&
        !question.toLowerCase().startsWith("/" + mode + " "))
    )
      throw Error(
        "Use Auto for multi-step commands or switch to the matching mode.",
      );
    if (!question.startsWith("/")) question = "/" + mode + " " + question;
  }
  if (question.length > 1000)
    throw Error(
      "Shorten the question to fit 1,000 characters including commands.",
    );
  if (!hasDocs && /^(?:\/[^|]+\|\s*)*\/pdf\s/i.test(question))
    throw Error("Upload a PDF first or choose a different mode.");
  return { session_id: session, question, use_memory: memory };
}

export function external(value) {
  try {
    const u = new URL(value);
    if (["http:", "https:"].includes(u.protocol) && !u.username && !u.password)
      return u.href;
  } catch {}
  return undefined;
}

// The history endpoint stores the formatted answer only. Use explicit step headers
// for display and never infer a successful tool status from archived text.
export function viewOf(turn) {
  const answer = turn.answer;
  const heads = [
    ...answer.matchAll(/^\[(S\d+)\] (pdf|web|calc|fx) · (.+)\n/gm),
  ];
  if (!heads.length && !turn.steps?.length) return null;
  const steps =
    turn.steps ??
    heads.map((h, i) => ({
      id: h[1],
      tool: h[2],
      task: h[3],
      output: answer.slice(h.index + h[0].length, heads[i + 1]?.index).trim(),
    }));
  const prefix = heads.length ? answer.slice(0, heads[0].index).trim() : answer;
  const summary = prefix
    .replace("Incomplete answer. Check the tool results below.", "")
    .trim();
  const state =
    turn.status ||
    (prefix.includes("Incomplete answer.") ? "partial" : "history");
  return { steps, summary, state };
}

// Only mark a calculation skipped when the backend explicitly rejected a missing dependency.
export function blockedCalc(step) {
  return (
    step.tool === "calc" &&
    step.ok === false &&
    /A required tool result was unavailable or unverified|Conversion skipped because|Population lookup failed/i.test(
      step.output,
    )
  );
}
