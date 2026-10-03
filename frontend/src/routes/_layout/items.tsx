import { createFileRoute, redirect } from "@tanstack/react-router"

/**
 * /items route — This was a legacy FastAPI template page.
 * The AdaptiveLearn AI platform does not use a generic "items" concept.
 * Redirect to the dashboard.
 */
export const Route = createFileRoute("/_layout/items")({
  component: () => null,
  beforeLoad: async () => {
    throw redirect({ to: "/" })
  },
  head: () => ({
    meta: [{ title: "AdaptiveLearn AI" }],
  }),
})
