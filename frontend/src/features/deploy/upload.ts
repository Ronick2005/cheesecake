import { ApiError, authHeaders } from "../../api/client";
import { projectSize, type Project } from "../../lib/project";
import { tar } from "../../lib/tar";

interface Upload {
  app: string;
  project: Project;
  note: string;
  port: string;
  isPreview: boolean;
  onProgress: (share: number) => void;
}

/**
 * Sends a project. Resolves as soon as the server starts deploying, because the app's page shows the
 * rest. This uses XMLHttpRequest because fetch cannot report upload progress.
 */
export async function uploadProject(upload: Upload): Promise<void> {
  const { app, project, note, port, isPreview, onProgress } = upload;
  const query = new URLSearchParams({ ping: "1", source: "browser", note: note.trim() });
  if (port) query.set("port", port);
  if (isPreview) query.set("preview", "1");
  const total = projectSize(project);
  const headers = await authHeaders();
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `/api/apps/${encodeURIComponent(app)}/deploy?${query}`);
    for (const [name, value] of Object.entries(headers)) request.setRequestHeader(name, value);
    request.upload.onprogress = (event) => onProgress(event.loaded / (event.total || total || 1));
    request.onreadystatechange = () => {
      if (request.readyState === XMLHttpRequest.LOADING && request.status === 200) resolve();
    };
    request.onload = () => {
      if (request.status === 200) resolve();
      else reject(new ApiError(refusal(request)));
    };
    request.onerror = () =>
      reject(new ApiError("The upload was interrupted. Check your connection and try again."));
    request.send(project.zip ?? tar(project.files));
  });
}

function refusal(request: XMLHttpRequest): string {
  try {
    return String((JSON.parse(request.responseText) as { error: unknown }).error);
  } catch {
    return `The server returned ${request.status}.`;
  }
}
