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
    GET: "bg-info/10 text-info border-info/30",
    POST: "bg-success/10 text-success border-success/30",
    PUT: "bg-warning/12 text-warning border-warning/30",
    PATCH: "bg-primary-soft text-primary border-primary/30",
    DELETE: "bg-danger/10 text-danger border-danger/30",
  }[method]

  return (
    <Card className="border-dashed border-warning/45 bg-warning/5 shadow-none">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertCircle className="size-5 text-warning" aria-hidden="true" />
            <CardTitle className="text-base font-semibold">{title}</CardTitle>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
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
              className="border-warning/35 text-warning text-xs"
            >
              Chờ API Backend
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
              <Code2 className="size-3.5 text-primary" aria-hidden="true" /> Đặc
              tả Hợp đồng API Tài liệu hóa
            </span>
            <span className="text-[11px]">Quản trị Kiến trúc</span>
          </div>

          {expectedPayload && (
            <div className="pt-1">
              <span className="text-muted-foreground">
                Dữ liệu gửi lên (Request):
              </span>
              <pre className="mt-1 overflow-x-auto rounded bg-card p-2 text-[11px] text-foreground border border-border/50">
                {expectedPayload}
              </pre>
            </div>
          )}

          {expectedResponse && (
            <div className="pt-1">
              <span className="text-muted-foreground">
                Phản hồi kỳ vọng (Response):
              </span>
              <pre className="mt-1 overflow-x-auto rounded bg-card p-2 text-[11px] text-foreground border border-border/50">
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
          <ShieldCheck
            className="size-3.5 text-success shrink-0"
            aria-hidden="true"
          />
          <span>
            Nguyên tắc kỹ thuật: Giao diện giữ trạng thái dự phòng trung thực,
            không sử dụng dữ liệu giả lập.
          </span>
        </div>
      </CardContent>
    </Card>
  )
}
