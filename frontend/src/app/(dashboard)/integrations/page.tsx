// Integrations — live connection status of the services wired into the control
// plane (Phase 8, Part 7). Real data from GET /system/integrations (infra health
// + configured credentials). Replaces the previous demo layer.
"use client";

import { Check, AlertTriangle, Database, Radio, Cpu, Sparkles, Mail, Activity, Newspaper } from "lucide-react";
import { PageHeading } from "@/components/ui/section-heading";
import { Card } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { WidgetNotice } from "@/components/dashboard/widget-notice";
import { api, type IntegrationStatus } from "@/lib/api-client";
import { useApiResource } from "@/lib/use-api";

const ICON: Record<string, typeof Database> = {
  Datastore: Database,
  "Bus/cache": Radio,
  LLM: Cpu,
  Embeddings: Sparkles,
  Email: Mail,
  Observability: Activity,
  News: Newspaper,
};

export default function IntegrationsPage() {
  const { data, error } = useApiResource(() => api.integrations());

  return (
    <>
      <PageHeading
        title="Integrations"
        subtitle="Datastores, model providers, and external tools wired into the control plane — live status from the running system."
      />

      {error ? (
        <Card hover={false}>
          <WidgetNotice icon={AlertTriangle} tone="error">
            Couldn’t load integration status.
          </WidgetNotice>
        </Card>
      ) : !data ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-32 animate-pulse rounded-[20px] bg-white/[0.04]" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((it: IntegrationStatus, i) => {
            const Icon = ICON[it.category] ?? Database;
            return (
              <Card
                key={it.name}
                delay={0.05 * i}
                glow={it.connected ? "emerald" : "none"}
                hover={false}
              >
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-3">
                    <div className="grid h-11 w-11 place-items-center rounded-xl bg-white/5 ring-1 ring-inset ring-white/10">
                      <Icon
                        className={it.connected ? "h-5 w-5 text-emerald-300" : "h-5 w-5 text-muted-foreground"}
                        strokeWidth={1.75}
                      />
                    </div>
                    <div>
                      <div className="text-sm font-semibold text-foreground">{it.name}</div>
                      <div className="text-xs text-muted-foreground">{it.category}</div>
                    </div>
                  </div>
                  <StatusPill
                    status={it.connected ? "operational" : "offline"}
                    label={it.connected ? "Connected" : "Not connected"}
                  />
                </div>

                <p className="mt-4 text-xs text-muted-foreground">{it.detail}</p>

                {it.connected && (
                  <div className="mt-3 flex items-center justify-end border-t border-white/[0.06] pt-3">
                    <span className="inline-flex items-center gap-1 text-[11px] text-emerald-300">
                      <Check className="h-3.5 w-3.5" /> Active
                    </span>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </>
  );
}
