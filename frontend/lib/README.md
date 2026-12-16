<h1 align="center">lib</h1>

# 1. Purpose

Shared code for the pages.

# 2. Contents

| File | What it is |
| --- | --- |
| `api.ts` | Types that mirror the backend's JSON, and `startSession` / `reviewSession` helpers |

# 3. Usage

```ts
import { startSession, reviewSession } from "../lib/api";
const session = await startSession("conditional probability");
await reviewSession(session.session_id, "revise", "harder", [session.questions[0].prompt]);
await reviewSession(session.session_id, "approve", "");
```
