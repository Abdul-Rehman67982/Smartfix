# SmartFix frontend

React, TypeScript, and Vite frontend foundation for the SmartFix FastAPI backend.

## Development

Use Node.js 22.18 or newer. Copy `.env.example` to `.env` and adjust the backend
proxy target if the local API is not listening on its default address.

```sh
npm install
npm run generate:api
npm run dev
```

The generated OpenAPI document is `openapi.json`, exported from FastAPI with
`app.openapi()`. Generated API code is written to `src/api/generated`; do not
edit those files manually. After backend API changes, export the document again
and run `npm run generate:api`.

On Windows, the generation script selects the pinned OXC WASM binding instead
of attempting to load a native parser binary.

`npm run typecheck` checks the application and tooling TypeScript projects.
`npm run build` runs that check before creating the production bundle.
`npm test` runs the isolated frontend authentication and route tests.

Authentication uses the generated login, refresh, logout, current-user, and
role-specific registration operations. Access and refresh credentials remain
in HttpOnly cookies; the CSRF token is held in memory and sent in the
`X-CSRF-Token` header. Registration creates an account but does not sign it in;
users are redirected to log in after registration.
The backend has no generic `/api/v1/auth/register` or session endpoint:
registration is provided by the customer and worker routes, and session
restoration uses `/api/v1/auth/me` with the available CSRF and refresh routes.

The customer area includes profile and saved-address management, professional
search and filters, list/map discovery, professional details, request history,
and reviews for completed assigned requests. Map display uses OpenStreetMap
tiles and browser geolocation is optional. Professional details support
discovery and comparison; requests still use the existing general request flow
and are not assigned directly to the viewed professional.

For a deployed frontend, set `VITE_API_BASE_URL` to the backend origin and
configure the backend's explicit CORS origin allowlist to include the frontend.
The development default uses Vite's `/api` proxy.
