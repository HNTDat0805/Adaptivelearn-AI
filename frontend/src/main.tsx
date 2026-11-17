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
import { ThemeProvider } from "./components/theme-provider"
import { Toaster } from "./components/ui/sonner"
import "./index.css"
import { routeTree } from "./routeTree.gen"

const apiBaseUrl = import.meta.env.VITE_API_URL ?? ""

client.setConfig({
  baseURL: apiBaseUrl,
  auth: () => localStorage.getItem("access_token") || "",
})

// Keep Axios internal context defaults in sync for direct client.instance callers
// (client.setConfig reassigns instance.defaults by spread, leaving Axios's bound defaults stale)
client.instance.defaults.baseURL = apiBaseUrl

client.instance.interceptors.request.use((config) => {
  if (apiBaseUrl && !config.baseURL && !config.url?.startsWith("http")) {
    config.baseURL = apiBaseUrl
  }
  const token = localStorage.getItem("access_token")
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

const handleApiError = (error: Error) => {
  if (error instanceof AxiosError && error.response?.status === 401) {
    localStorage.removeItem("access_token")
    if (window.location.pathname !== "/login") {
      window.location.href = "/login"
    }
  }
}
const queryClient = new QueryClient({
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
