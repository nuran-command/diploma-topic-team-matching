# DC — Diploma Connect

This desktop prototype follows a diploma project at Astana IT University from first sign-in to supervisor review. The records and scores illustrate the flow.

## Review and edit

Open [the editable design](https://www.figma.com/design/V6QzCMHVZXtygwqhlHIbJo?node-id=2-2) or [play the student flow](https://www.figma.com/proto/V6QzCMHVZXtygwqhlHIbJo/Diploma-Connect?node-id=2-2&starting-point-node-id=2%3A2&scaling=scale-down-width). The Figma file has separate starting points for students, supervisors and department staff. Edit text and shapes inside the frames. Layers named “Go to” hold the prototype links.

For an offline review, open `index.html` and use the tabs or clickable areas to explore the twelve screens. Sign-in, submissions and decisions are simulated. Only the React application connects to the API.

## Files

- `screens/01-dashboard.svg` — student overview and next steps.
- `screens/02-explore-topics.svg` — search, filters, availability, and ranked topic cards.
- `screens/03-topic-details.svg` — project requirements, recommendation explanation, supervisor, and application entry.
- `screens/04-my-team.svg` — current team, role coverage, and suggested teammates.
- `screens/05-supervisor.svg` — application review queue and supervision capacity.
- `screens/06-administrator.svg` — department allocation and supervisor quotas.
- `screens/07-applications.svg` — student application timeline and feedback.
- `screens/08-student-profile.svg` — development role, skills and interests.
- `screens/09-sign-in.svg` — university sign-in and activation entry.
- `screens/10-link-account.svg` — first Microsoft Entra ID connection.
- `screens/11-application-review.svg` — supervisor decision and applicant roster.
- `screens/12-activation.svg` — one-time code and password setup.
- `tokens.json` — colors, spacing, typography, and radii.
- `generate.cjs` — dependency-free SVG generator.
- `ux-spec.md` — component behavior, flows, states, and responsive guidance.

## Regenerate

Run `node design/generate.cjs` from the repository root. The generator uses the illustrations in `art/` and the photo in `frontend/public/art/aitu-campus.jpg`. The standalone design archive includes a copy of the photo in `art/`.

Edit the generator before rebuilding SVGs. Regeneration overwrites the exported files. Updates to the Figma file and to Git are independent. Review both when changing a flow.
