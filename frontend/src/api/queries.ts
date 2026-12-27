/** Everything the dashboard reads. Changes call refresh() with the keys they affect. */

import { keepPreviousData, QueryClient, queryOptions } from "@tanstack/react-query";
import { api, unwrap, type AppDetail } from "./client";

export const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

export const refresh = (...key: string[]) => queryClient.invalidateQueries({ queryKey: key });

export const configQuery = queryOptions({
  queryKey: ["config"],
  queryFn: () => unwrap(api.GET("/api/config")),
  staleTime: 60_000,
});

export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: () => unwrap(api.GET("/api/me")),
  staleTime: 60_000,
});

export const overviewQuery = queryOptions({
  queryKey: ["admin"],
  queryFn: () => unwrap(api.GET("/api/admin")),
  refetchInterval: 60_000,
});

export const securityQuery = queryOptions({
  queryKey: ["security"],
  queryFn: () => unwrap(api.GET("/api/security")),
});

export const securityLogQuery = queryOptions({
  queryKey: ["admin", "security"],
  queryFn: () => unwrap(api.GET("/api/admin/security")),
});

export const inviteQuery = (code: string) =>
  queryOptions({
    queryKey: ["invite", code],
    queryFn: () => unwrap(api.GET("/api/invites/{code}", { params: { path: { code } } })),
    retry: false,
  });

export const deviceQuery = (code: string) =>
  queryOptions({
    queryKey: ["device", code],
    queryFn: () => unwrap(api.GET("/api/device/{code}", { params: { path: { code } } })),
    retry: false,
    staleTime: Infinity,
  });

// ---- tenants

export const tenantQuery = (slug: string) =>
  queryOptions({
    queryKey: ["tenant", slug],
    queryFn: () => unwrap(api.GET("/api/tenants/{slug}", { params: { path: { slug } } })),
    retry: false,
  });

export const activityQuery = (slug: string) =>
  queryOptions({
    queryKey: ["tenant", slug, "activity"],
    queryFn: () => unwrap(api.GET("/api/tenants/{slug}/activity", { params: { path: { slug } } })),
  });

export const appsQuery = (tenant: string) =>
  queryOptions({
    queryKey: ["tenant", tenant, "apps"],
    queryFn: () => unwrap(api.GET("/api/apps")),
    refetchInterval: 4000,
  });

export const deploymentsQuery = (tenant: string) =>
  queryOptions({
    queryKey: ["tenant", tenant, "deployments"],
    queryFn: () => unwrap(api.GET("/api/deployments")),
    refetchInterval: 4000,
  });

// ---- one app

export const appQuery = (name: string) =>
  queryOptions({
    queryKey: ["app", name],
    queryFn: () => unwrap(api.GET("/api/apps/{name}", { params: { path: { name } } })),
    refetchInterval: 3000,
  });

export const historyQuery = (app: AppDetail) =>
  queryOptions({
    // Asked again whenever the app's versions change.
    queryKey: ["app", app.name, "history", app.deployment, app.recent],
    queryFn: () =>
      unwrap(api.GET("/api/apps/{name}/history", { params: { path: { name: app.name } } })),
    placeholderData: keepPreviousData,
  });

export const deploymentQuery = (name: string, version: number) =>
  queryOptions({
    queryKey: ["app", name, "deployment", version],
    queryFn: () =>
      unwrap(
        api.GET("/api/apps/{name}/deployments/{version}", { params: { path: { name, version } } }),
      ),
    refetchInterval: (query) => (query.state.data?.status === "building" ? 1000 : false),
    retry: 10, // a restart of the server should not end the progress display
  });

export const changesQuery = (name: string, version: number) =>
  queryOptions({
    queryKey: ["app", name, "changes", version],
    queryFn: () =>
      unwrap(
        api.GET("/api/apps/{name}/deployments/{version}/changes", {
          params: { path: { name, version } },
        }),
      ),
    staleTime: Infinity,
  });

export type Period = "day" | "week";

export const healthQuery = (name: string, range: Period) =>
  queryOptions({
    queryKey: ["app", name, "health", range],
    queryFn: () =>
      unwrap(api.GET("/api/apps/{name}/health", { params: { path: { name }, query: { range } } })),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  });

export const envQuery = (name: string) =>
  queryOptions({
    queryKey: ["env", name],
    queryFn: () => unwrap(api.GET("/api/apps/{name}/env", { params: { path: { name } } })),
    staleTime: 0,
    gcTime: 0, // secrets do not stay in memory after leaving the page
  });

export const dockerfileQuery = (name: string) =>
  queryOptions({
    queryKey: ["dockerfile", name],
    queryFn: () => unwrap(api.GET("/api/apps/{name}/dockerfile", { params: { path: { name } } })),
    gcTime: 0,
  });
