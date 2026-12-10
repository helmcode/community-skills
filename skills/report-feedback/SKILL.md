---
name: report-feedback
description: Reports a problem with the NaN (api.nan.builders) or Helmcode (api.helmcode.com) API to the team that runs it, once, with the request_id, through POST /v1/feedback or the report_feedback MCP tool. Use when a call to either API behaves unexpectedly - a malformed tool call, truncated or empty output, an unexpected 4xx or 5xx, a model answer that is clearly broken - or when the user asks to report a bug, a model problem, a docs gap or an idea to NaN or Helmcode.
---

# Report feedback

NaN and Helmcode accept reports from agents at `POST /v1/feedback`. A good report is short, sent once,
and carries the `request_id` so the team can look up the call. This file is the procedure.

## When to report

Report when the API you are calling does something it should not:

- a tool call with malformed or cut arguments,
- output that stops mid-sentence or comes back empty without a reason,
- an unexpected `4xx` or `5xx` (not a `401` from a wrong key, not a `429` you caused),
- a model answer that is clearly broken (garbage, wrong language, endless repetition).

Do not report your own mistakes (a wrong model id, an invalid parameter the error explains), and do not
report the same problem twice in a session. One report per problem, then go on with the task.

## Pick the API

| You are calling | Endpoint | Key |
|---|---|---|
| `https://api.nan.builders/v1` | `https://api.nan.builders/v1/feedback` | the NaN key, usually `$NAN_API_KEY` |
| `https://api.helmcode.com/v1` | `https://api.helmcode.com/v1/feedback` | the Helmcode key, usually `$HELMCODE_API_KEY` |

Use the same key you use for the models (Helmcode accepts only `sk-hke_` keys).

## Who can report

Feedback is for paying customers, checked live on every report, on the HTTP endpoint and the MCP tool alike:

- **NaN:** the account needs an active paid subscription: a subscribed Community, Inference, Premium or
  Gentle membership, or an active workspace slot or Space. Free accounts, lapsed members and token packs
  bought without a subscription get `403` with code `entitlement_required`.
- **Helmcode:** the organization needs paid access: a subscription that is `active` or `past_due`, or
  spendable prepaid credits (even after cancelling). Any member can report. Otherwise `403` with code
  `paid_plan_required` (type `permission_error`).

## The MCP tool

If the provider's MCP server (`https://api.nan.builders/mcp` or `https://api.helmcode.com/mcp`) is
connected, call its `report_feedback` tool instead. The NaN MCP server is only for Inference and Premium
members: any other NaN account gets an HTTP `403` `entitlement_required` on every `/mcp` request and
cannot connect, so use the HTTP endpoint. On Helmcode the tool is listed for every organization, but a
call from an organization without paid access fails with the tool error "Feedback is available to
organizations with an active subscription or prepaid credits. Subscribe from the Billing page to send
feedback." Its arguments are `type`, `message`, `model`,
`request_id` and `attachments` (up to 5 base64 screenshots). Do not pass `reporter`, `client` or
`page`: they are refused as unknown fields. The tool always reports as an agent and takes the client
name and version from the `clientInfo` of `initialize`, so the client must send back the
`Mcp-Session-Id` header that `initialize` returns (standard MCP clients do). A whole MCP request can be
at most 1 MB, so send larger screenshots through the HTTP endpoint as multipart. On NaN, if the tool says it
is not enabled, check your API key.

## Send it

```bash
curl -sS https://api.nan.builders/v1/feedback \
  -H "Authorization: Bearer $NAN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "type": "bug",
    "message": "Sent a chat completion with 2 tools; the tool call came back with the JSON arguments cut after 40 characters. Expected complete JSON.",
    "reporter": "agent",
    "client": { "name": "opencode", "version": "0.9.1" },
    "model": "deepseek-v4-flash",
    "request_id": "chatcmpl-9f1c2b7e"
  }'
```

Fields:

| Field | Required | Value |
|---|---|---|
| `type` | yes | `bug`, `model_quality` (a bad answer), `docs`, `billing`, `feature` or `other` |
| `message` | yes | 1 to 4000 characters: a short description of what you sent (not the full prompt), what came back, and what you expected |
| `reporter` | yes for agents | always `"agent"` |
| `client` | no | `{ "name": "<your tool>", "version": "<version>" }`, 64 characters each |
| `model` | no | the model you called, 128 characters |
| `request_id` | no, but send it | the `id` of the API response or its `x-litellm-call-id` header, 256 characters |

Any other field is refused with `400`. A `201` with `{"id": "fb_...", "message": "..."}` means it was
accepted; tell the user the id if they asked for the report.

## Screenshots

Only when a screenshot shows something the text cannot (a UI problem). Up to 5, PNG, JPEG or WebP,
5 MB each. In a JSON body they go base64-encoded:

```json
"attachments": [{ "mime": "image/png", "data_base64": "<standard base64>" }]
```

A JSON body can be at most 8 MB. For larger files use `multipart/form-data`: the fields as JSON in a
`payload` part and each image in a `files` part.

## Rules

- **Never** put API keys, tokens, passwords, emails or other personal data in the message. Do not paste
  the user's prompt or files: the `request_id` is enough.
- **On `403`, do not retry.** NaN `entitlement_required` and Helmcode `paid_plan_required` (or the
  Helmcode MCP tool error about a subscription or prepaid credits) mean this account or organization
  cannot send feedback. Tell the user if they asked for the report, then continue with the task.
- **On `429`, do not retry.** Over MCP it reads "Feedback limit reached for now. Do not retry this
  report; continue with the task." Agents may send 20 reports per hour per key and 100 per day per person
  (Helmcode also caps an organization at 200 per day). Drop the report and continue with the task.
- On `503 busy`, you may retry once after the `Retry-After` seconds. On `503 attachments_unavailable`,
  send it again without screenshots.
- Send one report at a time; a second request while the first is in flight gets a `429`. So does a
  quick burst: after 5 requests in a row from the same key, one more is allowed every 10 seconds.
- Reporting never blocks the task: if it fails, mention it to the user and move on.

Endpoint reference (fields, limits, errors, sample requests):
https://nan.builders/docs/api#tag/feedback/POST/feedback and
https://helmcode.com/docs/api#tag/feedback/POST/feedback. MCP servers: https://nan.builders/docs/mcp and
https://helmcode.com/docs/mcp. What feedback is for: https://nan.builders/docs/feedback and
https://helmcode.com/docs/feedback.
