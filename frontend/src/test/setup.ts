import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";
import { queryClient } from "../api/queries";
import { toasts } from "../lib/toast";
import { firstStep } from "../session/first-step";
import { takeKeys } from "../session/keys";
import { tenantSlug } from "../session/tenant";

// jsdom does not know modal dialogs yet.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
};

beforeEach(() => {
  takeKeys({ access: "key", renewal: "renewal", seconds: 600 });
  firstStep.set(null);
  tenantSlug.set(null);
  toasts.set([]);
});
afterEach(() => {
  cleanup();
  queryClient.clear();
});
