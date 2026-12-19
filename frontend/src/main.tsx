import {
  MutationCache,
  QueryCache,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query"
import { createRouter, RouterProvider } from "@tanstack/react-router"
import { AxiosError } from "axios"
import { StrictMode } from "react"
import ReactDOM from "react-dom/client"
import { client } from "./client/client.gen"
import { ThemeProvider } from "./components/Common/ThemeProvider"
import { Toaster } from "./components/ui/sonner"
import {
  clearSessionTokens,
  getAccessToken,
  installAuthInterceptors,
} from "./services/authSession"
import "./index.css"
import { routeTree } from "./routeTree.gen"

const rawApiUrl = (import.meta.env.VITE_API_URL ?? "").trim()
const isRemoteBrowserHost =
  typeof window !== "undefined" &&
  window.location.hostname !== "localhost" &&
  window.location.hostname !== "127.0.0.1"
const isLocalApiTarget =
  /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(rawApiUrl)
const apiBaseUrl = isRemoteBrowserHost && isLocalApiTarget ? "" : rawApiUrl

client.setConfig({
  baseURL: apiBaseUrl,
  auth: () => getAccessToken() || "",
})

// Keep Axios internal context defaults in sync for direct client.instance callers
// (client.setConfig reassigns instance.defaults by spread, leaving Axios's bound defaults stale)
client.instance.defaults.baseURL = apiBaseUrl

installAuthInterceptors(client.instance, apiBaseUrl)

const handleApiError = (error: Error) => {
  if (error instanceof AxiosError && error.response?.status === 401) {
    clearSessionTokens()
    if (window.location.pathname !== "/login") {
      window.location.href = "/login"
    }
  }
}
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (failureCount, error) => {
        if (
          error instanceof AxiosError &&
          error.response?.status &&
          [401, 403, 404].includes(error.response.status)
        ) {
          return false
        }
        return failureCount < 1
      },
    },
  },
  queryCache: new QueryCache({
    onError: handleApiError,
  }),
  mutationCache: new MutationCache({
    onError: handleApiError,
  }),
})

const router = createRouter({ routeTree })
declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router
  }
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider defaultTheme="light" storageKey="vite-ui-theme">
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
        <Toaster richColors closeButton />
      </QueryClientProvider>
    </ThemeProvider>
  </StrictMode>,
)
