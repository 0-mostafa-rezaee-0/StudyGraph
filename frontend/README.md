<h1 align="center">Frontend</h1>

# 1. Purpose

A one-page Next.js app where you start a study session and act as the human reviewer.

# 2. Contents

| Path | What it is |
| --- | --- |
| `app/` | Pages, layout and styles |
| `lib/` | Typed client for the backend API |
| `package.json` | Next.js 16 and React 19, plus TypeScript for type-checking |
| `next.config.mjs`, `tsconfig.json` | Build and TypeScript settings |

# 3. Usage

```bash
npm install
npm run dev          # http://localhost:3000 (backend on http://localhost:8000)
npm run typecheck
npm run build
```

Set `NEXT_PUBLIC_API_URL` if the backend runs somewhere else.
