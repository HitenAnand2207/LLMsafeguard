import { Safeguard } from "llmsafeguard";

/** Hides values in `text`. Labels in `saved`, from session.export(), keep their meaning. */
export function startChat(text, names, saved) {
  const values = names.split(/[,\n]/).map((name) => name.trim()).filter(Boolean);
  const guard = new Safeguard({ custom: values.length ? [{ type: "NAME", values }] : [] });
  const session = saved ? guard.load(saved) : guard.session();
  return { session, safe: session.protect(text), report: guard.scan(text) };
}
