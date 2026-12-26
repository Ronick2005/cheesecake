import { useOutletContext } from "react-router";
import type { AppDetail } from "../../api/client";

/** The app whose page is open. The tabs get it from AppPage, which keeps it up to date. */
export const useApp = () => useOutletContext<AppDetail>();
