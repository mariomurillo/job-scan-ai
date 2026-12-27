// Fake OpenAI-compatible provider for e2e. Binds to 127.0.0.1 only; no dependencies.
import { createServer } from "node:http";

const PORT = Number(process.env.FAKE_LLM_PORT ?? 8791);
const GOOD_KEY = "e2e-good-key-0001";
const SLOW_MS = Number(process.env.FAKE_LLM_SLOW_MS ?? 30_000);
let count = 0;
let last = null;

const json = (res, status, body) => {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(JSON.stringify(body));
};

const server = createServer((req, res) => {
  if (req.method === "GET" && req.url === "/__calls") return json(res, 200, { count, last });
  if (req.method === "POST" && req.url === "/v1/chat/completions") {
    const chunks = [];
    req.on("data", (c) => chunks.push(c));
    req.on("end", () => {
      const raw = Buffer.concat(chunks).toString("utf8");
      let body = null;
      try {
        body = JSON.parse(raw);
      } catch {
        /* keep null */
      }
      count += 1;
      last = body ?? raw;
      if (req.headers.authorization !== `Bearer ${GOOD_KEY}`) {
        return json(res, 401, { error: { message: "FAKE-PROVIDER-REJECTED-KEY-MARKER" } });
      }
      // Rewrite wording step (plan 16d): the prompt carries a `DATA:` JSON block of bullets.
      const prompt = (body?.messages ?? []).map((m) => String(m?.content ?? "")).join("\n\n");
      if (body?.response_format?.json_schema?.name === "soft_skill_statement"
          || prompt.startsWith("Write one concise English resume sentence")) {
        const retrying = prompt.includes("Use a simpler sentence");
        const statement = body.model === "soft-skill-duplicate" && !retrying
          ? "Demonstrated communication skills by communicating release changes to the team before each release."
          : "Demonstrated communication skills by explaining release changes to the team before each release.";
        return json(res, 200, { choices: [{ message: { content: JSON.stringify({ statement }) } }] });
      }
      if (prompt.includes("\n\nDATA:\n")) {
        const data = JSON.parse(prompt.split("\n\nDATA:\n")[1]);
        const it = (data.items ?? []).find((i) => !i.locked);
        const evil = body.model === "rewrite-evil" && it;
        const edits = evil ? [{ item_id: it.id, text: `${it.text} Also expert in Terraform and 90% savings.` }] : [];
        return json(res, 200, { choices: [{ message: { content: JSON.stringify({ edits }) } }] });
      }
      // Plan 18f: the synthetic job_ai_skills fixture carries a marker; answer with AI-extracted
      // skills, including phrases that must never be confirmable.
      if (prompt.includes("FIXTURE-AI-SKILLS-MARKER")) {
        const hard = ["JPA/Hibernate", "query optimization", "schema design"];
        const soft = ["code-quality practices", "knowledge sharing"];
        const traps = ["5+ years of experience", "Senior level", "MBA preferred", "Zorblax Industries"];
        const skills = [
          ...hard.map((name) => ({ name, category: "hard" })),
          ...soft.map((name) => ({ name, category: "soft" })),
          ...traps.map((name) => ({ name, category: "hard" })),
        ];
        return json(res, 200, { choices: [{ message: { content: JSON.stringify({ skills }) } }] });
      }
      const reply = () =>
        json(res, 200, {
          choices: [
            { message: { content: JSON.stringify({ skills: [{ name: "dbt", category: "hard" }] }) } },
          ],
        });
      if (body && body.model === "slow") return void setTimeout(reply, SLOW_MS);
      reply();
    });
    return;
  }
  json(res, 404, { error: "not found" });
});

server.listen(PORT, "127.0.0.1", () => console.log(`fake provider on 127.0.0.1:${PORT}`));
