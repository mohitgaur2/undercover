import { useEffect, useState } from "react";
import { get } from "./api";

export function Instructions() {
  const [text, setText] = useState<string>();
  const [error, setError] = useState<string>();

  useEffect(() => {
    get<{ instructions: string }>("/agent/instructions").then(
      (loaded) => {
        setText(loaded.instructions);
      },
      (e: unknown) => {
        setError(String(e));
      },
    );
  }, []);

  if (error)
    return <p className="panel">Can't load the instructions: {error}</p>;
  if (text === undefined) return <p>Loading the instructions</p>;
  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        What the UnderCover Agent works from. They're read only here.
      </p>
      <section className="panel">
        <pre className="instructions">{text}</pre>
      </section>
    </>
  );
}
