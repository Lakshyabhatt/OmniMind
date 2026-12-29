import React from "react";
import {
  BookOpen,
  Globe,
  Calculator,
  ArrowLeftRight,
  RotateCcw,
  ArrowUpRight,
  CircleCheck,
  CircleAlert,
  ChevronRight,
} from "lucide-react";
import { Answer, Body } from "./Answer";
import { viewOf, external, blockedCalc } from "./agent";

const tools = {
  pdf: [BookOpen, "PDF search"],
  web: [Globe, "Web search"],
  calc: [Calculator, "Calculator"],
  fx: [ArrowLeftRight, "Exchange rate"],
};
const labels = {
  complete: "Complete",
  partial: "Partial answer",
  failed: "Unable to answer",
  history: "Saved answer",
};

function Evidence({ step }) {
  const { output, tool, sources } = step;
  if (tool === "web" && output.startsWith("Web search failed"))
    return (
      <div className="whitespace-pre-wrap">
        {output
          .split("\n")
          .filter((line) => !line.startsWith("https://duckduckgo.com/?"))
          .join("\n")}
      </div>
    );
  if (tool === "pdf" || tool === "calc" || !sources)
    return <Body text={output} />;
  const links = sources.filter((s) => external(s.url));
  if (!links.length) return <Body text={output} />;
  // Keep any unverified extracts visible. Remove only duplicate link lists.
  const body = output
    .split("\nWeb sources\n")[0]
    .split("\n")
    .filter((line) => !links.some((l) => l.url === line.trim()))
    .join("\n")
    .trim();
  const snippets = output.split("\nWeb sources\n")[1];
  return (
    <>
      <div className="whitespace-pre-wrap">{body}</div>
      <div className="references">
        {links.map((link, i) => (
          <a
            key={i}
            href={external(link.url)}
            target="_blank"
            rel="noopener noreferrer"
          >
            <Globe />
            <span>
              {link.reference && "[" + link.reference + "] "}
              {link.title}
              <small>{new URL(link.url).hostname}</small>
            </span>
            <ArrowUpRight className="ml-auto" />
          </a>
        ))}
      </div>
      {snippets && !step.ok && (
        <details>
          <summary>Search snippets</summary>
          <div className="whitespace-pre-wrap">{snippets}</div>
        </details>
      )}
    </>
  );
}
export function AgentReply({ turn, retry, busy }) {
  const view = viewOf(turn);
  if (!view) return <Answer text={turn.answer} />;
  const { steps, summary, state } = view;
  const chain =
    steps.some(blockedCalc) &&
    steps.some((s) => s.tool === "web" && s.ok === false);
  return (
    <Answer text={turn.answer}>
      <div className={"result " + state}>
        <div className="outcome">
          {labels[state]}
          {turn.saved === false ? " · Not saved" : ""}
        </div>
        {chain && (
          <button
            disabled={busy}
            onClick={() => retry(turn.question, turn.memory ?? false)}
          >
            <RotateCcw /> Retry search and calculation
          </button>
        )}
        {summary && (
          <div className="synthesis">
            <Body text={summary} />
          </div>
        )}
        {steps.map((step) => {
          const [Icon, label] = tools[step.tool];
          const Status = step.ok ? CircleCheck : CircleAlert;
          return (
            <details
              className="step"
              key={step.id}
              open={!summary || step.ok === false || steps.length === 1}
            >
              <summary>
                <ChevronRight className="twist" />
                <Icon />
                <b>
                  {step.id} · {label}
                </b>
                <span className="task" title={step.task}>
                  {step.task}
                </span>
                {typeof step.ok === "boolean" && (
                  <span className={step.ok ? "passed" : "missed"}>
                    <Status />
                    {step.ok
                      ? "Done"
                      : blockedCalc(step)
                        ? "Skipped"
                        : "Incomplete"}
                  </span>
                )}
              </summary>
              <div className="evidence">
                {blockedCalc(step) ? (
                  <div>
                    Calculation skipped because an earlier step did not provide
                    a verified number.
                  </div>
                ) : step.tool === "web" &&
                  step.output.startsWith("Web search failed.") &&
                  chain ? (
                  <>
                    <div>
                      Search did not return a verified number. Retry both steps
                      or enter the number in Calculator mode.
                    </div>
                    <details>
                      <summary>Search details</summary>
                      <Evidence step={step} />
                    </details>
                  </>
                ) : (
                  <Evidence step={step} />
                )}
                {!chain &&
                  step.ok === false &&
                  step.tool === "web" &&
                  !step.task.includes("|") &&
                  step.task.length <= 995 && (
                    <button
                      disabled={busy}
                      title={"Search again in a separate turn: " + step.task}
                      onClick={() => retry("/web " + step.task, false)}
                    >
                      <RotateCcw />
                      Retry web only
                    </button>
                  )}
              </div>
            </details>
          );
        })}
        {turn.warnings?.length > 0 && (
          <small className="warnings">{turn.warnings.join(" ")}</small>
        )}
        {!chain && ["failed", "partial"].includes(state) && (
          <button
            disabled={busy}
            onClick={() => retry(turn.question, turn.memory ?? false)}
          >
            <RotateCcw />
            Retry question
          </button>
        )}
      </div>
    </Answer>
  );
}
