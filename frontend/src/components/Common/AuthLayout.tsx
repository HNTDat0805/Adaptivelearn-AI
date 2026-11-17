import {
  Brain,
  CheckCircle2,
  Lock,
  Sparkles,
  TrendingUp,
} from "lucide-react"

import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { Badge } from "@/components/ui/badge"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-svh lg:grid-cols-2">
      {/* Left Column: Branded Showcase Panel */}
      <div className="relative hidden lg:flex flex-col justify-between overflow-hidden bg-gradient-to-br from-teal-950 via-slate-900 to-zinc-950 p-12 text-white">
        {/* Decorative background glows */}
        <div className="absolute -top-24 -left-24 size-96 rounded-full bg-teal-500/15 blur-3xl pointer-events-none" />
        <div className="absolute -bottom-24 -right-24 size-96 rounded-full bg-amber-500/10 blur-3xl pointer-events-none" />

        {/* Top: Logo & Version */}
        <div className="relative z-10 flex items-center justify-between">
          <Logo variant="full" asLink={true} className="brightness-125" />
          <Badge
            variant="outline"
            className="border-teal-500/30 bg-teal-500/10 text-teal-300 font-mono text-xs"
          >
            v0.1.0 Ready
          </Badge>
        </div>

        {/* Center: Value Propositions */}
        <div className="relative z-10 my-auto max-w-md space-y-8">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-teal-400/10 px-3 py-1 text-xs font-semibold text-teal-300 border border-teal-400/20 mb-4">
              <Sparkles className="size-3.5" />
              <span>Intelligent EdTech Infrastructure</span>
            </div>
            <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Personalized learning powered by real-time AI.
            </h2>
            <p className="mt-4 text-sm text-zinc-300 leading-relaxed">
              Dynamically calibrating exercises, tracking Bayesian mastery, and
              delivering actionable teacher intelligence — all with privacy-first
              edge proctoring.
            </p>
          </div>

          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-lg border border-white/10 bg-white/5 p-3.5 backdrop-blur-xs">
              <div className="rounded-md bg-teal-500/20 p-2 text-teal-300">
                <Brain className="size-5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">
                  Dynamic Knowledge Tracing
                </h3>
                <p className="text-xs text-zinc-400 mt-0.5">
                  BKT & IRT difficulty adaptation ensures students learn at the
                  optimal frontier.
                </p>
              </div>
            </div>

            <div className="flex items-start gap-3 rounded-lg border border-white/10 bg-white/5 p-3.5 backdrop-blur-xs">
              <div className="rounded-md bg-amber-500/20 p-2 text-amber-300">
                <Lock className="size-5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">
                  Privacy-First Proctoring
                </h3>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Local edge inference with zero raw webcam video or audio
                  storage on servers.
                </p>
              </div>
            </div>

            <div className="flex items-start gap-3 rounded-lg border border-white/10 bg-white/5 p-3.5 backdrop-blur-xs">
              <div className="rounded-md bg-emerald-500/20 p-2 text-emerald-300">
                <TrendingUp className="size-5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">
                  Teacher Intelligence Cockpit
                </h3>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Cohort mastery heatmaps and instant at-risk alerts to intervene
                  before students fall behind.
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Bottom: Trust & Compliance */}
        <div className="relative z-10 flex items-center justify-between border-t border-white/10 pt-6 text-xs text-zinc-400">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="size-4 text-teal-400" />
            <span>100% Automated Test Suite Passing</span>
          </div>
          <span>Strict 2-Role RBAC Architecture</span>
        </div>
      </div>

      {/* Right Column: Form Container */}
      <div className="flex flex-col gap-4 p-6 md:p-10">
        <div className="flex justify-between items-center">
          <div className="lg:hidden">
            <Logo variant="full" asLink={true} />
          </div>
          <div className="ml-auto">
            <Appearance />
          </div>
        </div>
        <div className="flex flex-1 items-center justify-center">
          <div className="w-full max-w-sm">{children}</div>
        </div>
        <Footer />
      </div>
    </div>
  )
}
