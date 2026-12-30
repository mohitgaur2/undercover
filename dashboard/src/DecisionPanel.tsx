import type { Claim } from "./api";
import { DECISION_LABELS, date, money } from "./format";

export function DecisionPanel({ claim }: Readonly<{ claim: Claim }>) {
  const { decision, payment } = claim;
  if (!decision) {
    return (
      <section className="panel">
        <h2>Decision</h2>
        <p className="muted">The agent hasn't decided this claim yet.</p>
      </section>
    );
  }
  return (
    <section className="panel">
      <h2>Decision</h2>
      <p className={`decision decision-${decision.decision}`}>
        {DECISION_LABELS[decision.decision]}
        {decision.decision === "approve" && (
          <span className="mono"> {money(decision.payout)}</span>
        )}
      </p>
      <p>{decision.reasons}</p>
      <p className="muted">{decision.policy_section}</p>
      {payment && (
        <p>
          Paid <span className="mono">{money(payment.amount)}</span> on{" "}
          {date(payment.paid_at)}
          {payment.signed_off_by && `, signed off by ${payment.signed_off_by}`}
        </p>
      )}
      {decision.decision === "approve" &&
        !payment &&
        claim.status === "decided" && <p>Not paid yet.</p>}
    </section>
  );
}
