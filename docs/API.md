# OmniMind API

Use OmniMind at `http://127.0.0.1:8765`. The [interactive API](http://127.0.0.1:8765/docs) and [OpenAPI schema](http://127.0.0.1:8765/openapi.json) describe the running server.

## Reproducible session

Run in PowerShell with the backend active. This example creates a new chat.

```powershell
$api = "http://127.0.0.1:8765"
$chat = Invoke-RestMethod -Method Post -Uri "$api/sessions" -ContentType "application/json" -Body '{"title":"API demo"}'
foreach ($q in @("calculate square of 50", "Double it.")) {
    $body = @{session_id=$chat.id; question=$q; use_memory=$true; refresh_web=$false} | ConvertTo-Json
    $reply = Invoke-RestMethod -Method Post -Uri "$api/agent/chat" -ContentType "application/json" -Body $body
    $reply.answer
}
Invoke-RestMethod -Uri "$api/history/$($chat.id)"
```

## Routes

| Method and path | Input or effect |
| --- | --- |
| GET /health | Service state and Gemini configuration flag. Does not check external connectivity. |
| GET /documents | List shared PDFs with IDs, names and byte sizes. |
| POST /upload | Send one to five text-readable PDFs in multipart field `files`. Limit 15 MiB per PDF. |
| DELETE /documents/{id} | Remove the PDF and update the shared index. Existing chat text remains. |
| GET /sessions | List available chats. |
| POST /sessions | JSON object containing a `title` of 1–80 characters. Returns the new ID. |
| GET /history/{id} | Read saved turns in chronological order. |
| DELETE /history/{id} | Clear the selected chat and its web cache. |
| POST /chat | Legacy document QA with `session_id`, `question` and optional `direct`. |
| POST /agent/chat | Run the agent with the fields below. |

## Agent request

Use an existing positive integer session ID. The question can contain up to 1,000 characters, including commands.

```json
{
  "session_id": 1,
  "question": "/calc 500 + 500",
  "use_memory": true,
  "refresh_web": false
}
```

Memory reads up to four recent turns. Turning it off skips prior context and still permits saving the new turn. A fresh lookup bypasses the in-process cache. The cache holds at most 128 entries across sessions. A service restart clears it.

## Example response

```json
{
  "session_id": 1,
  "status": "complete",
  "answer": "[S1] calc · 500 + 500\n500 + 500 = 1000",
  "steps": [
    {
      "id": "S1",
      "tool": "calc",
      "task": "500 + 500",
      "ok": true,
      "output": "500 + 500 = 1000",
      "sources": []
    }
  ],
  "saved": true,
  "warnings": []
}
```

- Inspect `status` even on HTTP 200. It can be `complete`, `partial` or `failed`. A partially successful answer can still be saved.
- Step IDs refer to tools. Numbered web references are local to their step. A source can contain `kind`, `title`, `page`, `quote`, `url` and `reference`.
- The response arrives after execution. History stores formatted text, not the live array of steps and timings.
- Typical errors include 404 for an unknown chat, 422 for invalid input and 503 for an unavailable planner or storage service. A duplicate PDF name returns 409.
