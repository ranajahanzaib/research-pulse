# Contributing

Contributions to Research Frontier Atlas are welcome. Issues and pull requests should describe the problem, the proposed change, and any data or methodological assumptions involved.

## Development setup

The frontend uses Next.js, React, TypeScript, and pnpm. From the repository root:

```sh
pnpm install --frozen-lockfile
pnpm dev
```

Then open `http://localhost:4173`. Python 3 is used by the API and data pipelines. Run `pnpm lint`, `pnpm typecheck`, and `pnpm build` for frontend checks.

## Change guidelines

- Preserve source provenance, corpus definitions, units, and denominators with data and metrics.
- Keep synthetic fixture records clearly identified and separate from observed records.
- Represent unavailable data as missing; do not substitute zero without a documented reason.
- Keep network acquisition bounded and make output paths explicit.
- Document methodological assumptions and user-visible limitations.
- Include focused tests for behavior changes and update documentation when behavior or data formats change.

## Pull requests

Use a clear title and summarize the user-visible change, implementation approach, and validation performed. Include screenshots for visual changes and describe any effects on existing release formats. Do not include API credentials, private data, or generated research releases in a contribution.
