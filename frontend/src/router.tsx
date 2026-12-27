import { createHashRouter, Navigate, type RouteObject } from "react-router";
import { AccountPage } from "./features/account/AccountPage";
import { DevicePage } from "./features/account/DevicePage";
import { AppPage } from "./features/app/AppPage";
import { HealthTab } from "./features/app/HealthTab";
import { LogsTab } from "./features/app/LogsTab";
import { SettingsTab } from "./features/app/SettingsTab";
import { SourceTab } from "./features/app/SourceTab";
import { VersionsTab } from "./features/app/VersionsTab";
import { AppsPage } from "./features/apps/AppsPage";
import { DeploymentsPage } from "./features/apps/DeploymentsPage";
import { DeployPage } from "./features/deploy/DeployPage";
import { ServerPage } from "./features/server/ServerPage";
import { ActivityPage } from "./features/tenants/ActivityPage";
import { InvitePage } from "./features/tenants/InvitePage";
import { MembersPage } from "./features/tenants/MembersPage";
import { NewTenantPage } from "./features/tenants/NewTenantPage";
import { NeedsTenant } from "./session/NeedsTenant";
import { Root } from "./session/Root";

export const routes: RouteObject[] = [
  {
    element: <Root />,
    children: [
      { path: "device/:code", element: <DevicePage /> },
      { path: "invite/:code", element: <InvitePage /> },
      { path: "account", element: <AccountPage /> },
      { path: "connected", element: null }, // back from GitHub or Google, see Root
      { path: "server", element: <ServerPage /> },
      { path: "new-tenant", element: <NewTenantPage /> },
      {
        element: <NeedsTenant />,
        children: [
          { path: "apps", element: <AppsPage /> },
          {
            path: "apps/:name",
            element: <AppPage />,
            children: [
              { index: true, element: <VersionsTab /> },
              { path: "health", element: <HealthTab /> },
              { path: "logs", element: <LogsTab /> },
              { path: "settings", element: <SettingsTab /> },
              { path: "source", element: <SourceTab /> },
            ],
          },
          { path: "new/:name?", element: <DeployPage /> },
          { path: "deployments", element: <DeploymentsPage /> },
          { path: "activity", element: <ActivityPage /> },
          { path: "members", element: <MembersPage /> },
        ],
      },
      { path: "*", element: <Navigate to="/apps" replace /> },
    ],
  },
];

// Addresses stay behind a # because ch and invite links use /#/device/CODE and /#/invite/CODE.
export const router = createHashRouter(routes);
