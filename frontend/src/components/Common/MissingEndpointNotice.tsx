import { AlertCircle, Code2, ShieldCheck } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

export interface MissingEndpointNoticeProps {
  title: string
  description: string
  endpoint: string
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"
  expectedPayload?: string
  expectedResponse?: string
  notes?: string
}

export function MissingEndpointNotice({
  title,
  description,
  endpoint,
  method,
  expectedPayload,
  expectedResponse,
  notes,
}: MissingEndpointNoticeProps) {
  const methodColor = {
    GET: "bg-blue-500/10 text-blue-600 border-blue-500/20",
    POST: "bg-emerald-500/10 text-emerald-600 border-emerald-500/20",
    PUT: "bg-amber-500/10 text-amber-600 border-amber-500/20",
    PATCH: "bg-purple-500/10 text-purple-600 border-purple-500/20",
    DELETE: "bg-rose-500/10 text-rose-600 border-rose-500/20",
  }[method]

  return (
    <Card className="border-dashed border-amber-500/40 bg-amber-50/10 dark:bg-amber-950/5">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertCircle className="size-5 text-amber-500" />
            <CardTitle className="text-base font-semibold">{title}</CardTitle>
          </div>
          <div className="flex items-center gap-2">
            <Badge
              variant="outline"
              className={`font-mono text-xs font-bold ${methodColor}`}
            >
              {method}
            </Badge>
            <Badge variant="secondary" className="font-mono text-xs">
              {endpoint}
            </Badge>
            <Badge
              variant="outline"
              className="border-amber-500/30 text-amber-600 text-xs"
            >
              Backend Pending
            </Badge>
          </div>
        </div>
        <CardDescription className="text-xs text-muted-foreground mt-1">
          {description}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 pt-0 text-xs">
        <div className="rounded-md bg-muted/60 p-3 font-mono space-y-2">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="flex items-center gap-1.5 font-sans font-medium text-foreground">
              <Code2 className="size-3.5 text-primary" /> Documented API
              Contract Specification
            </span>
            <span className="text-[11px]">Architecture Governance</span>
          </div>

          {expectedPayload && (
            <div className="pt-1">
              <span className="text-muted-foreground">Request Payload:</span>
              <pre className="mt-1 overflow-x-auto rounded bg-background/80 p-2 text-[11px] text-foreground">
                {expectedPayload}
              </pre>
            </div>
          )}

          {expectedResponse && (
            <div className="pt-1">
              <span className="text-muted-foreground">Expected Response:</span>
              <pre className="mt-1 overflow-x-auto rounded bg-background/80 p-2 text-[11px] text-foreground">
                {expectedResponse}
              </pre>
            </div>
          )}

          {notes && (
            <p className="text-[11px] text-muted-foreground pt-1 border-t border-border/50">
              {notes}
            </p>
          )}
        </div>

        <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
          <ShieldCheck className="size-3.5 text-emerald-500 shrink-0" />
          <span>
            Engineering Rule: Frontend preserves graceful fallbacks without
            hardcoded mocks or fabricated responses.
          </span>
        </div>
      </CardContent>
    </Card>
  )
}
