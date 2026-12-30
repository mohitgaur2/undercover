import { useEffect, useState } from "react";
import { get, type ClaimSummary, type Status } from "./api";
import { STATUS_LABELS, date, money, words } from "./format";
import { unsettled, usePoll } from "./poll";
import { StatusBadge } from "./StatusBadge";

const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "awaiting_signoff",
  "decided",
];

export function Queue() {
  const [claims, setClaims] = useState<ClaimSummary[]>();
  const [error, setError] = useState<string>();
  const tick = usePoll(claims?.some((c) => unsettled(c.status)) ?? false);

  useEffect(() => {
    get<ClaimSummary[]>("/claims").then(setClaims, (e: unknown) => {
      setError(String(e));
    });
  }, [tick]);

  if (error) return <p className="panel">Can't load the queue: {error}</p>;
  if (!claims) return <p>Loading the queue</p>;

  return (
    <>
      <h1>Claims queue</h1>
      <section className="counts" aria-label="Claims by state">
        {STATUSES.map((status) => (
          <div key={status} className={`count count-${status}`}>
            <span className="number">
              {claims.filter((c) => c.status === status).length}
            </span>
            <span>{STATUS_LABELS[status]}</span>
          </div>
        ))}
      </section>
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Submitted</th>
              <th className="amount">Claimed</th>
              <th className="amount">Payout</th>
              <th>State</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{words(claim.claim_type)}</td>
                <td>{date(claim.submitted_on)}</td>
                <td className="amount mono">{money(claim.amount_claimed)}</td>
                <td className="amount mono">
                  {claim.payout === null ? "" : money(claim.payout)}
                </td>
                <td>
                  <StatusBadge status={claim.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
