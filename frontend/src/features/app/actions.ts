import { api, unwrap } from "../../api/client";
import { refresh } from "../../api/queries";
import { toast } from "../../lib/toast";

export async function makeLive(name: string, version: number): Promise<void> {
  const params = { path: { name } };
  const body = { id: version };
  const { notes } = await unwrap(api.POST("/api/apps/{name}/rollback", { params, body }));
  toast([`Version ${version} is live`, ...notes].join("\n"));
  await refresh("app", name);
}

export async function openPreview(name: string, version: number): Promise<void> {
  const params = { path: { name } };
  const body = { id: version };
  const { notes } = await unwrap(api.POST("/api/apps/{name}/preview", { params, body }));
  toast([`Preview of version ${version} is open for an hour`, ...notes].join("\n"));
  await refresh("app", name);
}

export async function closePreview(name: string): Promise<void> {
  await api.DELETE("/api/apps/{name}/preview", { params: { path: { name } } });
  toast("Preview closed");
  await refresh("app", name);
}

export async function deployNewest(name: string): Promise<void> {
  await api.POST("/api/apps/{name}/source/deploy", { params: { path: { name } } });
  await refresh("app", name);
}
