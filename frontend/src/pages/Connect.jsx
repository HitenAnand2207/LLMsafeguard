import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth";
import { CodeBlock, usePageTitle } from "../ui";

const snippets = (base, model) => ({
  Python: `from openai import OpenAI

client = OpenAI(
    base_url="${base}/v1",
    api_key="YOUR_SAFEGUARD_KEY",
)

answer = client.chat.completions.create(
    model="${model}",
    messages=[{"role": "user", "content": "Reply to jane@example.com"}],
)
print(answer.choices[0].message.content)`,
  JavaScript: `import OpenAI from "openai";

const client = new OpenAI({
  baseURL: "${base}/v1",
  apiKey: process.env.SAFEGUARD_KEY,
});

const answer = await client.chat.completions.create({
  model: "${model}",
  messages: [{ role: "user", content: "Reply to jane@example.com" }],
});
console.log(answer.choices[0].message.content);`,
  curl: `curl ${base}/v1/chat/completions \\
  -H "Authorization: Bearer YOUR_SAFEGUARD_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"messages": [{"role": "user", "content": "Reply to jane@example.com"}]}'`,
});

export default function Connect() {
  usePageTitle("Connect an app");
  const { config } = useAuth();
  const [language, setLanguage] = useState("Python");
  const all = snippets(window.location.origin, config?.default_model || "openai/gpt-oss-120b");
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Connect an app</h1>
          <p>Safeguard speaks the OpenAI chat format. Point your existing client here and use a <Link to="/app/keys">Safeguard API key</Link>.</p>
        </div>
      </div>
      <div className="samples" role="group" aria-label="Language">
        {Object.keys(all).map((name) => (
          <button key={name} type="button" aria-pressed={language === name} onClick={() => setLanguage(name)}>{name}</button>
        ))}
      </div>
      <CodeBlock code={all[language]} />
      <section className="prose notes">
        <h2>Good to know</h2>
        <ul>
          <li>Keep the key on your server. Anyone who has it can use your account.</li>
          <li>A blocked request comes back with status 403 and the reason. Handle it like any other API error.</li>
          <li>Streaming and tool calls work. Images are refused, because they can't be scanned.</li>
          <li>The model's answers are passed through as they are. Only what you send is checked.</li>
        </ul>
        <p><a href="/docs">Full API reference</a></p>
      </section>
    </>
  );
}
