import { createFileRoute, Link } from "@tanstack/react-router"
import { BarChart3, BookOpen, Sparkles } from "lucide-react"

import { AdaptiveGuidance } from "@/components/Adaptive/AdaptiveGuidance"
import { Button } from "@/components/ui/button"

export const Route = createFileRoute("/_layout/user/recommendations")({
  component: UserRecommendationsPage,
  head: () => ({
    meta: [
      {
        title: "Gợi ý Học tập AI - AdaptiveLearn AI",
      },
    ],
  }),
})

export function UserRecommendationsPage() {
  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight flex items-center gap-2">
            <Sparkles className="size-7 text-primary" />
            Gợi ý Học tập &amp; Trợ lý AI
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Đề xuất bước học tiếp theo được cá nhân hóa, điều chỉnh độ khó, chẩn
            đoán thành thạo chủ đề và kế hoạch ôn tập trọng tâm.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" asChild>
            <Link to="/user/analytics">
              <BarChart3 className="mr-2 size-4" />
              Phân tích Thành thạo
            </Link>
          </Button>
          <Button variant="outline" size="sm" asChild>
            <Link to="/user/courses">
              <BookOpen className="mr-2 size-4" />
              Khóa học của tôi
            </Link>
          </Button>
        </div>
      </div>

      <AdaptiveGuidance />
    </div>
  )
}

export default UserRecommendationsPage
