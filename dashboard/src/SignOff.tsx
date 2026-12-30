import { useEffect, useState } from "react";
import { get, post, type Claim, type Handler } from "./api";
import { money } from "./format";

export function SignOff({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: (claim: Claim) => void }>) {
  const [handlers, setHandlers] = useState<Handler[]>([]);
  const [handlerId, setHandlerId] = useState("");
  const [error, setError] = useState<string>();

  useEffect(() => {
    get<Handler[]>("/handlers").then(
      (loaded) => {
        setHandlers(loaded);
        setHandlerId(loaded[0]?.handler_id ?? "");
      },
      (e: unknown) => {
        setError(String(e));
      },
    );
  }, []);

  const signOff = () => {
    post<Claim>(`/claims/${claim.claim_id}/sign-off`, {
      handler_id: handlerId,
    }).then(onSignedOff, (e: unknown) => {
      setError(String(e));
    });
  };

  return (
    <section className="panel signoff">
      <h2>Waiting for sign-off</h2>
      <p>
        The payout of{" "}
        <span className="mono">{money(claim.decision?.payout ?? 0)}</span> is
        over the $1,000.00 approval limit. The payment waits until a handler
        signs off.
      </p>
      <div className="signoff-form">
        <label>
          Handler{" "}
          <select
            value={handlerId}
            onChange={(e) => {
              setHandlerId(e.target.value);
            }}
          >
            {handlers.map((h) => (
              <option key={h.handler_id} value={h.handler_id}>
                {h.name}, {h.role}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={signOff} disabled={!handlerId}>
          Sign off and pay
        </button>
      </div>
      {error && <p className="error">{error}</p>}
    </section>
  );
}
