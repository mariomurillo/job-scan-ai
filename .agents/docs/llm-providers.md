# AI skill extraction: provider guide

## 1. What it is and the default
ResuMatch can ask an AI model to suggest extra skills found in the job description. Every
suggestion is verified against the job text and merged into the normal report. It is **off by
default** (provider `none`): the app, the reports and the golden tests work the same without it.
You choose the provider and model on the **Settings** page; API keys are never typed there.

## 2. A subscription is not an API key
Consumer subscriptions (Gemini Pro/Advanced, ChatGPT Plus, Claude.ai Pro/Max) **do not include
API access**. Create an API key in the provider's developer console. It is billed separately,
per use.

## 3. Path A: the CLI
```bash
make configure-llm        # asks for the provider, reads the key with hidden input
# restart the app, then pick the provider in Settings
```
Also: `scripts/configure-llm --status | --list | --remove --provider X`, and
`--provider X --stdin` for automation.

## 4. Path B: manual
```bash
cp .env.example .env && chmod 600 .env
echo 'RESUMATCH_GEMINI_API_KEY=your-key' >> .env     # no quotes or spaces
```
Restart the app. Providers (defaults come from the app and may change; the model can be
edited in Settings):

| Id | Variable | Default model | Where to get a key |
|---|---|---|---|
| `ollama` | none (local) | `llama3.2` | https://ollama.com |
| `gemini` | `RESUMATCH_GEMINI_API_KEY` | `gemini-3.5-flash-lite` | https://aistudio.google.com/apikey |
| `anthropic` | `RESUMATCH_ANTHROPIC_API_KEY` | `claude-haiku-5-5` | https://console.anthropic.com/settings/keys |
| `openai` | `RESUMATCH_OPENAI_API_KEY` | `gpt-6-luna` | https://platform.openai.com/api-keys |
| `openrouter` | `RESUMATCH_OPENROUTER_API_KEY` | you choose | https://openrouter.ai/keys |
| `mistral` | `RESUMATCH_MISTRAL_API_KEY` | `mistral-small-latest` | https://console.mistral.ai/api-keys |
| `groq` | `RESUMATCH_GROQ_API_KEY` | `openai/gpt-oss-20b` | https://console.groq.com/keys |
| `deepseek` | `RESUMATCH_DEEPSEEK_API_KEY` | `deepseek-flash` | https://platform.deepseek.com/api_keys |
| `xai` | `RESUMATCH_XAI_API_KEY` | `grok-4.20-0309-non-reasoning` | https://console.x.ai |
| `azure_openai` | `RESUMATCH_AZURE_OPENAI_API_KEY` | your deployment | Azure portal |
| `openai_compatible` | `RESUMATCH_COMPAT_API_KEY` | you choose | your server |

**Not verified with real keys.** The adapters are tested only against fake servers. These
details have not been checked against the live services: the Gemini endpoint and schema field,
the xAI host (`api.grok.com`), the Mistral request format, and the Azure `api-key` header and
`api-version` handling. If a connection test fails for one of them, please report it.

## 5. Docker
Put the same `.env` next to `docker-compose.yml`; compose loads it with `env_file`
(`required: false` needs Docker Compose 2.24 or newer). Apply changes with
`docker compose up -d`.

Ollama running on the host: in Settings choose Ollama and type the Base URL
`http://host.docker.internal:11434`. That exact name counts as local (no consent). On Linux
compose maps it with `extra_hosts: host-gateway`, and Ollama must listen on an interface the
container can reach, for example `OLLAMA_HOST=0.0.0.0`. That also exposes Ollama to your LAN;
use a firewall if that matters.

## 6. When a restart is needed
Adding, rotating or removing a key needs a restart (keys are read once at startup). Changing
provider, model or URL in Settings does not.

## 7. Rotate and delete
Run `scripts/configure-llm --provider X` again to replace a key, or `--remove --provider X`
to delete it, then restart. Also revoke the key in the provider's console.

## 8. What is sent
For a standard scan, only the job description text, truncated to 12,000 characters, plus a fixed instruction. Your
resume, name, email and phone are never sent. Remote providers need your consent (a checkbox
in Settings); changing the URL clears it. Local targets (loopback, `localhost`,
`host.docker.internal`) need none. Revoke consent by choosing "Disabled" or unticking it.
Env-only mode: `RESUMATCH_LLM_PROVIDER`, `RESUMATCH_LLM_MODEL`, `RESUMATCH_LLM_URL` and
`RESUMATCH_LLM_REMOTE_CONSENT` pin values and lock those fields in Settings
(`RESUMATCH_LLM_ALLOW_REMOTE` is a deprecated alias of the consent variable).

### Resume text for the improved CV (opt-in, separate consent)
The optional AI wording of the improved CV is a different, larger disclosure and has its own
consent: **sending resume text**, given per provider and host (Settings, or the checkbox on the
generate screen), cleared when the URL changes or consent is revoked. Env-only mode:
`RESUMATCH_LLM_RESUME_CONSENT`. Local targets need none. Without it the API answers
`409 resume_consent_required` and nothing is sent. For a rewrite, the provider can receive the job description, bullets,
summary, verified titles, skills and years of experience. This includes bullet statements
copied from another draft unless you set `options.polish_user_facts=false`. The app masks
detected personal details and employers locally. It excludes entry dates, education, file
names, fact IDs and attestations. Redaction is pattern based: client or project names inside a bullet can still
identify you (see [resume-generation.md](resume-generation.md)). Normal scans still send only the job description.

When you request wording for a soft skill, the provider receives the skill name and your
redacted note. If you choose to include context, it also receives the redacted excerpts
shown in the preview for the selected experience. The app omits the full CV, other
experiences, the job description and database identifiers. Remote providers require
current consent for resume wording with that provider and host. Review the text before
sending it. Pattern-based redaction can miss identifying details. The app checks the
proposal against the current draft and adds it when you confirm and save it.

## 9. Threat model and limits
Keys live in `.env` as plain text (mode `0600`, gitignored). Anyone who can read that file or
the process environment (`docker inspect`, `/proc`) gets them; there is no encryption at rest.
Keys are not in the database, reports, logs or `make backup` archives (checked by
`backend/tests/security/test_key_never_leaks.py`). After restoring a backup on another machine,
enter the keys again with `make configure-llm`. The app has no login: do not publish it on a
network. Requests to link-local and cloud-metadata addresses are always blocked.

## 10. Cost
One request per scan, about 3,000 input tokens and a short answer: typically a fraction of a
cent to a few cents depending on the model (rough estimate; check current prices). Set a spend
limit in the provider's console. Azure OpenAI: enter the resource endpoint, the deployment
name as the model, and optionally the `api-version`. If the provider fails or exceeds the
budget (20 s remote, 8 s local) the scan still succeeds with the warning `llm_unavailable`.
Other warning codes: `llm:<provider>` (AI used) and `llm_not_configured` (selected but no key
or consent).
