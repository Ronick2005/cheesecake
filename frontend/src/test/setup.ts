import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";
import { queryClient } from "../api/queries";
import { toasts } from "../lib/toast";
import { sessionToken, tenantSlug } from "../session/token";

// jsdom does not know modal dialogs yet.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
};

beforeEach(() => {
  sessionToken.set("token");
  tenantSlug.set(null);
  toasts.set([]);
});
afterEach(() => {
  cleanup();
  queryClient.clear();
});
