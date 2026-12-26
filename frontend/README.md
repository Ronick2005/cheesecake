# Cheesecake dashboard

```
src/
  api/          client.ts, queries.ts, and schema.d.ts, which is generated from the server
  session/      who is signed in, and which tenant is on screen
  features/     one folder per part of the dashboard
  components/   what several features share
  cake/         the drawings: slices for apps, layers for versions
  lib/          helpers without React components
  styles/       plain CSS. tokens.css holds the colors, see ../docs/design.md
  test/         the pretend server, and tests that use the dashboard like a person
```

`npm run dev` starts it with live reload and passes `/api` on to `http://127.0.0.1:7070`. Set
`CHEESECAKE_SERVER` to use another server.
