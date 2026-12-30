import { useEffect, useState } from "react";
import { get, type Claim, type ClaimHistory, type Policy } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { date, money, words } from "./format";
import { unsettled, usePoll } from "./poll";
import { SignOff } from "./SignOff";
import { StatusBadge } from "./StatusBadge";
import { Steps } from "./Steps";

function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  return (
    <section className="panel">
      <h2>Policy</h2>
      <dl>
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{policy.plan_details.name}</dd>
        <dt>Add-ons</dt>
        <dd>{policy.add_on_details.map((a) => a.name).join(", ") || "None"}</dd>
        <dt>Bought</dt>
        <dd>
          {date(policy.purchased_on)}, through {policy.sold_through}
        </dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination}, {date(policy.trip.departs_on)} to{" "}
          {date(policy.trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
      </dl>
    </section>
  );
}

function HistoryPanel({ history }: Readonly<{ history: ClaimHistory }>) {
  return (
    <section className="panel">
      <h2>Claim history</h2>
      <p className="muted">Customer since {date(history.customer_since)}</p>
      {history.previous_claims.length === 0 ? (
        <p>No earlier claims.</p>
      ) : (
        <ul className="plain">
          {history.previous_claims.map((c) => (
            <li key={c.claim_id}>
              <span className="mono">{c.claim_id}</span>, {date(c.filed_on)}:{" "}
              {c.summary}. {words(c.outcome)},{" "}
              <span className="mono">{money(c.amount_paid)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ClaimDetails({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>The claim</h2>
      <p className="muted">
        {words(claim.claim_type)} in {claim.incident_location} on{" "}
        {date(claim.incident_date)}, submitted {date(claim.submitted_on)}
      </p>
      <blockquote className="story">{claim.story}</blockquote>
      <table>
        <thead>
          <tr>
            <th>Item</th>
            <th>Category</th>
            <th className="amount">Amount</th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{words(item.category)}</td>
              <td className="amount mono">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th colSpan={2}>Total claimed</th>
            <td className="amount mono">{money(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
      <h3>Documents</h3>
      {claim.documents.map((doc) => (
        <details key={doc.name} className="document">
          <summary>{doc.name}</summary>
          <p>{doc.content}</p>
        </details>
      ))}
    </section>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const [claim, setClaim] = useState<Claim>();
  const [policy, setPolicy] = useState<Policy>();
  const [history, setHistory] = useState<ClaimHistory>();
  const [error, setError] = useState<string>();
  const tick = usePoll(claim !== undefined && unsettled(claim.status));
  const policyId = claim?.policy_id;
  const customerId = claim?.customer_id;

  useEffect(() => {
    get<Claim>(`/claims/${claimId}`).then(setClaim, (e: unknown) => {
      setError(String(e));
    });
  }, [claimId, tick]);

  useEffect(() => {
    if (!policyId || !customerId) return;
    const fail = (e: unknown) => {
      setError(String(e));
    };
    get<Policy>(`/policies/${policyId}`).then(setPolicy, fail);
    get<ClaimHistory>(`/customers/${customerId}/history`).then(
      setHistory,
      fail,
    );
  }, [policyId, customerId]);

  if (error)
    return (
      <p className="panel">
        Can't load {claimId}: {error}
      </p>
    );
  if (!claim) return <p>Loading {claimId}</p>;

  return (
    <>
      <p>
        <a href="#/">Back to the queue</a>
      </p>
      <div className="title">
        <h1>
          <span className="mono">{claim.claim_id}</span> {claim.customer_name}
        </h1>
        <StatusBadge status={claim.status} />
      </div>
      <p className="summary">{claim.summary}</p>
      <div className="columns">
        <div>
          {claim.status === "awaiting_signoff" && (
            <SignOff claim={claim} onSignedOff={setClaim} />
          )}
          <DecisionPanel claim={claim} />
          <ClaimDetails claim={claim} />
        </div>
        <div>
          <Steps steps={claim.steps} />
          {policy && <PolicyPanel policy={policy} />}
          {history && <HistoryPanel history={history} />}
        </div>
      </div>
    </>
  );
}
